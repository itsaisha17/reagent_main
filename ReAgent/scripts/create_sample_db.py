"""Creates a small, reproducible sales database (placeholder for Teammate 3's)."""
import random
import sqlite3
from datetime import date, timedelta
from pathlib import Path

SCHEMA = """
CREATE TABLE customers (customer_id INTEGER PRIMARY KEY, name TEXT, region TEXT);
CREATE TABLE products (product_id INTEGER PRIMARY KEY, name TEXT, category TEXT, price REAL);
CREATE TABLE orders (order_id INTEGER PRIMARY KEY,
    customer_id INTEGER REFERENCES customers(customer_id), order_date TEXT,
    status TEXT CHECK (status IN ('completed','cancelled','returned')));
CREATE TABLE order_items (item_id INTEGER PRIMARY KEY,
    order_id INTEGER REFERENCES orders(order_id),
    product_id INTEGER REFERENCES products(product_id), quantity INTEGER, unit_price REAL);
"""


def create_db(path: str = "data/sales.db", seed: int = 42):
    rng = random.Random(seed)
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.unlink(missing_ok=True)
    conn = sqlite3.connect(path)
    conn.executescript(SCHEMA)
    regions = ["North", "South", "East", "West"]
    conn.executemany("INSERT INTO customers VALUES (?,?,?)",
                     [(i, f"Customer {i}", rng.choice(regions)) for i in range(1, 51)])
    products = [(1, "Laptop", "Electronics", 55000.0), (2, "Phone", "Electronics", 22000.0),
                (3, "Headphones", "Accessories", 2500.0), (4, "Keyboard", "Accessories", 1500.0),
                (5, "Desk", "Furniture", 8000.0), (6, "Chair", "Furniture", 6000.0)]
    conn.executemany("INSERT INTO products VALUES (?,?,?,?)", products)
    item_id = 0
    for order_id in range(1, 301):
        day = date(2025, 1, 1) + timedelta(days=rng.randrange(365))
        status = rng.choices(["completed", "cancelled", "returned"], [85, 10, 5])[0]
        conn.execute("INSERT INTO orders VALUES (?,?,?,?)",
                     (order_id, rng.randint(1, 50), day.isoformat(), status))
        for product in rng.sample(products, rng.randint(1, 3)):
            item_id += 1
            conn.execute("INSERT INTO order_items VALUES (?,?,?,?,?)",
                         (item_id, order_id, product[0], rng.randint(1, 4), product[3]))
    conn.commit()
    conn.close()
    return str(path)


if __name__ == "__main__":
    print("Created", create_db())
