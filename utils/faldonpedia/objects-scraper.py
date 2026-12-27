#! env python3

# builtin imports
import sys
sys.path.insert(0, "./src")

from typing import Tuple
import json

# sqlalchemy imports
from sqlalchemy import create_engine
from sqlalchemy.orm import Session

# class imports
from Items import Item, ItemTypeTable, ItemType, Equipable, Weapon
from AbstractBase import Base


def read_file(filename:str)->bytes:
    with open(filename, "rb") as f:
        data = f.read()

    return data

def chunkify(object_data:bytearray):
    """Splits a bytearray into 499 byte chunks.

    Args:
        object_data : A bytearray object.

    Returns:
        A list of bytearray objects, each containing 499 bytes.
    """

    if len(object_data) % 499:
        raise ValueError(
            f"objects.dat size {len(object_data)} is not a multiple of "
            f"the 499-byte record size ({len(object_data) % 499} trailing bytes)")
    num_chunks = len(object_data) // 499
    chunks = []

    for i in range(num_chunks):
        start = i * 499
        end = start + 499
        chunk = object_data[start:end]
        chunks.append(chunk)

    return chunks

def init_item_type_table(session):

    for idx,current_type in enumerate(ItemType):
        session.add(ItemTypeTable(type=current_type.name, id=idx))

    session.commit()

def main():
    objects = read_file('./data/objects.dat')
    with open('./json/object-schema.json', 'r') as f:
        schema_dict = json.loads(f.read())
    
    engine = create_engine("sqlite:///./db/faldon-data.sqlite", echo=False)
    Base.metadata.create_all(engine)
    # We have to do this because of sqlalchemy magic
    # If this isn't done the tables aren't automatically created
    from Items import Item, ItemTypeTable, ItemType, Equipable, Weapon

    chunks = chunkify(objects)
    weapons = []
    equipable = []
    for obj_id, obj in enumerate(chunks):
        parsed_object = Item(obj_id+1, obj, schema_dict)
        match ItemType(parsed_object.item_data['item_type']):
            case ItemType.WEAPON:
                weapons.append(Weapon(obj_id+1, obj, schema_dict))
            case _:
                equipable.append(Equipable(obj_id+1, obj, schema_dict))
    with Session(engine) as session:
        for model in (Weapon, Equipable, Item, ItemTypeTable):
            session.query(model).delete()
        session.commit()
        init_item_type_table(session)
        session.add_all(equipable)
        session.add_all(weapons)
        session.commit()
    print(f"wrote {len(chunks)} items ({len(weapons)} weapons) to {engine.url}")

if __name__ == "__main__":
    main()
