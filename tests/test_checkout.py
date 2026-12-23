import unittest
from sqlalchemy import create_engine
from sqlalchemy.orm import Session

from backend.app.database import Base
from backend.app.models import User, Restaurant, Dish
from backend.app.services import commerce as shop
from backend.app.services.constraints import remember


class CheckoutTests(unittest.TestCase):
    def setUp(self):
        engine = create_engine("sqlite://")
        Base.metadata.create_all(engine)
        self.db = Session(engine, autoflush=False)
        self.addCleanup(self.db.close)
        self.user = User(email="test@example.org", password_hash="unused", default_budget=3000)
        venue = Restaurant(id="r", name="House", cuisine="South", city="Bengaluru",
                           lat=12, lng=77, rating=4, open_hours="all")
        venue.dishes = [Dish(id=name, name=name, price=200, prep_minutes=10, rating=4,
                             veg_type="veg", allergens=allergens)
                        for name, allergens in (("rice", []), ("nuts", ["peanut"]))]
        self.db.add_all([self.user, venue])
        self.db.commit()

    def test_limits_include_fee_and_survive_followup(self):
        remember(self.db, self.user.id, "under ₹400, no peanuts")
        remember(self.db, self.user.id, "make it two")
        with self.assertRaises(shop.CommerceError):
            shop.add_to_cart_service(self.db, self.user, "nuts")
        shop.add_to_cart_service(self.db, self.user, "rice")
        with self.assertRaises(shop.CommerceError):
            shop.update_cart_item_service(self.db, self.user, "rice", 2)

    def test_approval_stages_and_replay(self):
        args = self.db, self.user
        shop.add_to_cart_service(*args, "rice", 10)
        key = shop.preview_order_service(*args)["confirmation_id"]
        for flag, code in [(True, "first_confirmation_required"), (False, "high_value_confirmation_required")]:
            with self.assertRaises(shop.CommerceError) as error:
                shop.place_order_service(*args, key, flag)
            self.assertEqual(error.exception.code, code)
        self.assertEqual(shop.place_order_service(*args, key, True)["total"], 2025)
        with self.assertRaises(shop.CommerceError):
            shop.place_order_service(*args, key, True)

    def test_edit_then_restore_invalidates_preview(self):
        args = self.db, self.user
        shop.add_to_cart_service(*args, "rice")
        key = shop.preview_order_service(*args)["confirmation_id"]
        for quantity in (2, 1):
            shop.update_cart_item_service(*args, "rice", quantity)
        with self.assertRaises(shop.CommerceError):
            shop.place_order_service(*args, key)

    def test_foreign_and_expired_confirmation(self):
        from datetime import datetime, timezone, timedelta
        from backend.app.models import OrderConfirmation
        args = self.db, self.user
        shop.add_to_cart_service(*args, "rice")
        key = shop.preview_order_service(*args)["confirmation_id"]
        other = User(email="other@example.org", password_hash="unused")
        self.db.add(other)
        self.db.commit()
        with self.assertRaises(shop.CommerceError) as error:
            shop.place_order_service(self.db, other, key)
        self.assertEqual(error.exception.code, "invalid_confirmation")
        self.db.get(OrderConfirmation, key).expires_at = datetime.now(timezone.utc) - timedelta(minutes=1)
        self.db.commit()
        with self.assertRaises(shop.CommerceError) as error:
            shop.place_order_service(*args, key)
        self.assertEqual(error.exception.code, "confirmation_expired")

    def test_swap_is_atomic_and_preserves_quantity(self):
        args = self.db, self.user
        self.db.get(Dish, "rice").spice_level = 5
        self.db.commit()
        shop.add_to_cart_service(*args, "rice", 2)
        key = shop.preview_order_service(*args)["confirmation_id"]
        remember(self.db, self.user.id, "no peanuts")
        with self.assertRaises(shop.CommerceError):
            shop.replace_cart_item_service(*args, "rice", "nuts", True)
        self.assertEqual(shop.view_cart_service(*args)["items"][0]["dish_id"], "rice")
        self.db.add(Dish(id="mild", name="Mild", restaurant_id="r", price=180,
                         prep_minutes=10, rating=4, veg_type="veg", spice_level=1))
        self.db.commit()
        result = shop.replace_cart_item_service(*args, "rice", "mild", True)
        self.assertEqual((result["items"][0]["dish_id"], result["total"]), ("mild", 385))
        with self.assertRaises(shop.CommerceError):
            shop.place_order_service(*args, key)

    def test_budget_is_not_a_delivery_deadline(self):
        budget, diet, blocked = remember(self.db, self.user.id, "₹300 ke andar, peanuts nahi, within 30 minutes")
        self.assertEqual((budget, diet, blocked), (300, "veg", {"peanut"}))

    def test_history_reset_preserves_limits(self):
        from backend.app.services.constraints import save_dialogue, reset_dialogue, recent_dialogue
        uid = self.user.id
        remember(self.db, uid, "no dairy")
        for n in range(6):
            save_dialogue(self.db, uid, str(n), "which dish?")
        self.assertEqual(len(recent_dialogue(self.db, uid)), 4)
        reset_dialogue(self.db, uid)
        self.assertEqual(recent_dialogue(self.db, uid), [])
        self.assertIn("dairy", remember(self.db, uid, "dosa")[2])
