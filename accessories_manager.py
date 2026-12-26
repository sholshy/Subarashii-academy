import os
import sys
import json
import shutil
import uuid
from utils import get_appdata_dir, get_resource_path

if getattr(sys, "frozen", False):
    DATA_DIR = os.path.join(get_appdata_dir(), "data")
else:
    DATA_DIR = os.path.join(os.path.dirname(__file__), "data")
ACCESSORIES_FILE = os.path.join(DATA_DIR, "accessories_inventory.json")

DEFAULT_ACCESSORIES = [
    {
        "id": "acc_booster_std",
        "name": "Sobre Booster Pack TCG",
        "cost": 2700.0,
        "sale_price": 4500.0,
        "stock": 48,
        "category": "Sobres"
    },
    {
        "id": "acc_carpeta_9p",
        "name": "Carpeta 9 Bolsillos (HunterCard)",
        "cost": 12990.0,
        "sale_price": 12990.0,
        "stock": 2,
        "category": "Carpetas"
    },
    {
        "id": "acc_carpeta_4p",
        "name": "Carpeta 4 Bolsillos (HunterCard)",
        "cost": 7990.0,
        "sale_price": 7990.0,
        "stock": 2,
        "category": "Carpetas"
    },
    {
        "id": "acc_deckbox_cuero",
        "name": "Deck Box Magnética Cuero",
        "cost": 8990.0,
        "sale_price": 8990.0,
        "stock": 3,
        "category": "Deck Box"
    },
    {
        "id": "acc_deckbox_std",
        "name": "Deck Box Estándar PP",
        "cost": 3990.0,
        "sale_price": 3990.0,
        "stock": 4,
        "category": "Deck Box"
    },
    {
        "id": "acc_porta_playmat",
        "name": "Porta Playmat Tubo Rígido",
        "cost": 6990.0,
        "sale_price": 6990.0,
        "stock": 3,
        "category": "Porta Playmat"
    },
    {
        "id": "acc_sleeves",
        "name": "Protectores / Sleeves Mate",
        "cost": 4990.0,
        "sale_price": 4990.0,
        "stock": 5,
        "category": "Protectores"
    }
]

class AccessoriesManager:
    def __init__(self, filepath=ACCESSORIES_FILE):
        self.filepath = filepath
        self.ensure_data_file()

    def ensure_data_file(self):
        os.makedirs(os.path.dirname(self.filepath), exist_ok=True)
        if not os.path.exists(self.filepath):
            if getattr(sys, "frozen", False):
                bundled = get_resource_path(os.path.join("data", "accessories_inventory.json"))
                if os.path.exists(bundled):
                    try:
                        shutil.copy2(bundled, self.filepath)
                        return
                    except Exception:
                        pass
            self.save_accessories(DEFAULT_ACCESSORIES)

    def load_accessories(self):
        self.ensure_data_file()
        try:
            with open(self.filepath, "r", encoding="utf-8") as f:
                data = json.load(f)
                if isinstance(data, list):
                    # Normalizar precios: si no tiene sale_price, asumir costo como precio de compra inicial
                    for item in data:
                        c = float(item.get("cost", 0.0))
                        item["cost"] = c
                        if "sale_price" not in item or item["sale_price"] is None:
                            item["sale_price"] = c
                        else:
                            item["sale_price"] = float(item["sale_price"])
                        item["profit"] = item["sale_price"] - item["cost"]

                    has_sobres = any(it.get("category") in ["Sobres", "Sobre"] for it in data)
                    if not has_sobres:
                        default_pack = {
                            "id": "acc_booster_std",
                            "name": "Sobre Booster Pack TCG",
                            "cost": 2700.0,
                            "sale_price": 4500.0,
                            "stock": 48,
                            "category": "Sobres",
                            "profit": 1800.0
                        }
                        data.append(default_pack)
                        self.save_accessories(data)

                    return data
                return DEFAULT_ACCESSORIES
        except Exception as e:
            print(f"Error loading accessories: {e}")
            return DEFAULT_ACCESSORIES

    def save_accessories(self, accessories):
        try:
            os.makedirs(os.path.dirname(self.filepath), exist_ok=True)
            with open(self.filepath, "w", encoding="utf-8") as f:
                json.dump(accessories, f, ensure_ascii=False, indent=2)
            return True
        except Exception as e:
            print(f"Error saving accessories: {e}")
            return False

    def add_accessory(self, name, cost, sale_price=None, stock=1, category="Accesorios"):
        items = self.load_accessories()
        c = float(cost)
        s = float(sale_price) if (sale_price is not None and sale_price != "") else c
        new_item = {
            "id": f"acc_{uuid.uuid4().hex[:8]}",
            "name": name.strip(),
            "cost": c,
            "sale_price": s,
            "stock": max(0, int(stock)),
            "category": category.strip() or "Accesorios"
        }
        items.append(new_item)
        self.save_accessories(items)
        return new_item

    def update_accessory(self, item_id, name=None, cost=None, sale_price=None, stock=None, category=None):
        items = self.load_accessories()
        found = False
        for item in items:
            if item.get("id") == item_id:
                if name is not None:
                    item["name"] = name.strip()
                if cost is not None:
                    item["cost"] = float(cost)
                if sale_price is not None:
                    item["sale_price"] = float(sale_price)
                elif "sale_price" not in item:
                    item["sale_price"] = item["cost"]
                if stock is not None:
                    item["stock"] = max(0, int(stock))
                if category is not None:
                    item["category"] = category.strip()
                item["profit"] = item["sale_price"] - item["cost"]
                found = True
                break
        if found:
            self.save_accessories(items)
        return found

    def delete_accessory(self, item_id):
        items = self.load_accessories()
        filtered = [it for it in items if it.get("id") != item_id]
        if len(filtered) != len(items):
            self.save_accessories(filtered)
            return True
        return False

    def adjust_stock(self, item_id, delta):
        items = self.load_accessories()
        for item in items:
            if item.get("id") == item_id:
                item["stock"] = max(0, item.get("stock", 0) + delta)
                self.save_accessories(items)
                return item["stock"]
        return None

    def deduct_accessories(self, item_ids):
        """Deduce 1 unidad de stock por cada ID en item_ids."""
        if not item_ids:
            return
        items = self.load_accessories()
        counts = {}
        for i_id in item_ids:
            if i_id and i_id != "none":
                counts[i_id] = counts.get(i_id, 0) + 1

        for item in items:
            i_id = item.get("id")
            if i_id in counts:
                deduct_qty = counts[i_id]
                item["stock"] = max(0, item.get("stock", 0) - deduct_qty)

        self.save_accessories(items)
