import sys
import os

BLOCK_SIZE = 512
MAGIC = b"4348PRJ3"

# B-Tree minimal degree = 10
T = 10
MAX_KEYS = 2 * T - 1      # 19
MAX_CHILDREN = 2 * T      # 20


def usage():
    print("Usage:")
    print("  python project3.py create <file.idx>")
    print("  python project3.py insert <file.idx> <key> <value>")
    print("  python project3.py search <file.idx> <key>")
    print("  python project3.py load <file.idx> <file.csv>")
    print("  python project3.py print <file.idx>")
    print("  python project3.py extract <file.idx> <out.csv>")


def err(msg):
    print(f"Error: {msg}")


def u64_to_bytes(n: int) -> bytes:
    return int(n).to_bytes(8, byteorder="big", signed=False)


def bytes_to_u64(b: bytes) -> int:
    return int.from_bytes(b, byteorder="big", signed=False)


def write_header(f, root_id: int, next_block_id: int):
    header = bytearray(BLOCK_SIZE)
    header[0:8] = MAGIC
    header[8:16] = u64_to_bytes(root_id)
    header[16:24] = u64_to_bytes(next_block_id)
    f.seek(0)
    f.write(header)
    f.flush()


def read_header(f):
    f.seek(0)
    block = f.read(BLOCK_SIZE)
    if len(block) != BLOCK_SIZE:
        return None
    if block[0:8] != MAGIC:
        return None
    root_id = bytes_to_u64(block[8:16])
    next_block_id = bytes_to_u64(block[16:24])
    return (root_id, next_block_id)


def open_and_validate(idx_file):
    if not os.path.exists(idx_file):
        err("file does not exist")
        return None

    try:
        f = open(idx_file, "rb+")
    except:
        err("could not open file")
        return None

    header = read_header(f)
    if header is None:
        f.close()
        err("invalid index file")
        return None

    return (f, header[0], header[1])


def block_offset(block_id: int) -> int:
    return block_id * BLOCK_SIZE


def read_block(f, block_id: int) -> bytes:
    f.seek(block_offset(block_id))
    data = f.read(BLOCK_SIZE)
    if len(data) != BLOCK_SIZE:
        return None
    return data


def write_block(f, block_id: int, data: bytes):
    f.seek(block_offset(block_id))
    f.write(data)
    f.flush()


# Node block (512 bytes): block_id, parent_id, num_keys, 19 keys, 19 values, 20 children
def make_empty_node(block_id: int, parent_id: int):
    return {
        "block_id": block_id,
        "parent_id": parent_id,
        "num_keys": 0,
        "keys": [0] * MAX_KEYS,
        "values": [0] * MAX_KEYS,
        "children": [0] * MAX_CHILDREN
    }


def pack_node(node) -> bytes:
    buf = bytearray(BLOCK_SIZE)

    buf[0:8] = u64_to_bytes(node["block_id"])
    buf[8:16] = u64_to_bytes(node["parent_id"])
    buf[16:24] = u64_to_bytes(node["num_keys"])

    off = 24
    for i in range(MAX_KEYS):
        buf[off:off + 8] = u64_to_bytes(node["keys"][i])
        off += 8

    for i in range(MAX_KEYS):
        buf[off:off + 8] = u64_to_bytes(node["values"][i])
        off += 8

    for i in range(MAX_CHILDREN):
        buf[off:off + 8] = u64_to_bytes(node["children"][i])
        off += 8

    return bytes(buf)


def unpack_node(data: bytes):
    if data is None or len(data) != BLOCK_SIZE:
        return None

    node = {}
    node["block_id"] = bytes_to_u64(data[0:8])
    node["parent_id"] = bytes_to_u64(data[8:16])
    node["num_keys"] = bytes_to_u64(data[16:24])

    node["keys"] = []
    node["values"] = []
    node["children"] = []

    off = 24
    for _ in range(MAX_KEYS):
        node["keys"].append(bytes_to_u64(data[off:off + 8]))
        off += 8

    for _ in range(MAX_KEYS):
        node["values"].append(bytes_to_u64(data[off:off + 8]))
        off += 8

    for _ in range(MAX_CHILDREN):
        node["children"].append(bytes_to_u64(data[off:off + 8]))
        off += 8

    return node


def read_node(f, block_id: int):
    return unpack_node(read_block(f, block_id))


def write_node(f, node):
    write_block(f, node["block_id"], pack_node(node))


def insert_into_leaf(node, key, value):
    n = int(node["num_keys"])
    i = n - 1

    while i >= 0 and key < node["keys"][i]:
        node["keys"][i + 1] = node["keys"][i]
        node["values"][i + 1] = node["values"][i]
        i -= 1

    node["keys"][i + 1] = key
    node["values"][i + 1] = value
    node["num_keys"] = n + 1


def btree_search(f, root_id: int, key: int):
    current_id = root_id

    while current_id != 0:
        node = read_node(f, current_id)
        if node is None:
            return None

        n = int(node["num_keys"])
        i = 0
        while i < n and key > node["keys"][i]:
            i += 1

        if i < n and key == node["keys"][i]:
            return (key, node["values"][i])

        child_id = node["children"][i]
        if child_id == 0:
            return None

        current_id = child_id

    return None


def find_leaf_for_insert(f, root_id: int, key: int):
    current_id = root_id

    while current_id != 0:
        node = read_node(f, current_id)
        if node is None:
            return None

        n = int(node["num_keys"])
        i = 0
        while i < n and key > node["keys"][i]:
            i += 1

        if node["children"][i] == 0:
            return node

        current_id = node["children"][i]

    return None


# In-order traversal used for print/extract
def inorder_traverse(f, node_id, visit):
    if node_id == 0:
        return

    node = read_node(f, node_id)
    if node is None:
        return

    n = int(node["num_keys"])

    for i in range(n):
        child_id = node["children"][i]
        if child_id != 0:
            inorder_traverse(f, child_id, visit)

        visit(node["keys"][i], node["values"][i])

    last_child = node["children"][n]
    if last_child != 0:
        inorder_traverse(f, last_child, visit)


def cmd_create(idx_file):
    if os.path.exists(idx_file):
        err("file already exists")
        return 1

    with open(idx_file, "wb") as f:
        write_header(f, 0, 1)

    return 0


def cmd_search(idx_file, key):
    res = open_and_validate(idx_file)
    if res is None:
        return 1

    f, root_id, next_block_id = res

    if root_id == 0:
        f.close()
        err("key not found")
        return 1

    found = btree_search(f, root_id, key)
    f.close()

    if found is None:
        err("key not found")
        return 1

    k, v = found
    print(f"{k},{v}")
    return 0


def cmd_insert(idx_file, key, value):
    res = open_and_validate(idx_file)
    if res is None:
        return 1

    f, root_id, next_block_id = res

    # empty tree => create root
    if root_id == 0:
        root_block = next_block_id
        root = make_empty_node(root_block, 0)
        insert_into_leaf(root, key, value)
        write_node(f, root)
        write_header(f, root_block, next_block_id + 1)
        f.close()
        return 0

    # non-empty tree => find leaf and insert if space
    leaf = find_leaf_for_insert(f, root_id, key)
    if leaf is None:
        f.close()
        err("could not locate leaf for insert")
        return 1

    n = int(leaf["num_keys"])

    # duplicate => overwrite value
    for i in range(n):
        if leaf["keys"][i] == key:
            leaf["values"][i] = value
            write_node(f, leaf)
            f.close()
            return 0

    if n >= MAX_KEYS:
        f.close()
        err("split not implemented yet")
        return 1

    insert_into_leaf(leaf, key, value)
    write_node(f, leaf)
    f.close()
    return 0


# Session 10: load
def cmd_load(idx_file, csv_file):
    if not os.path.exists(csv_file):
        err("csv file does not exist")
        return 1

    with open(csv_file, "r") as inp:
        for line in inp:
            line = line.strip()
            if line == "":
                continue
            parts = line.split(",")
            if len(parts) != 2:
                err("invalid csv line")
                return 1
            try:
                k = int(parts[0].strip())
                v = int(parts[1].strip())
            except:
                err("invalid csv numbers")
                return 1

            rc = cmd_insert(idx_file, k, v)
            if rc != 0:
                return rc

    return 0


# print
def cmd_print(idx_file):
    res = open_and_validate(idx_file)
    if res is None:
        return 1

    f, root_id, next_block_id = res

    if root_id == 0:
        f.close()
        return 0

    def printer(k, v):
        print(f"{k},{v}")

    inorder_traverse(f, root_id, printer)
    f.close()
    return 0


# extract
def cmd_extract(idx_file, out_csv):
    if os.path.exists(out_csv):
        err("output file already exists")
        return 1

    res = open_and_validate(idx_file)
    if res is None:
        return 1

    f, root_id, next_block_id = res

    with open(out_csv, "w") as out:
        def writer(k, v):
            out.write(f"{k},{v}\n")

        if root_id != 0:
            inorder_traverse(f, root_id, writer)

    f.close()
    return 0


def main():
    if len(sys.argv) < 3:
        usage()
        return 1

    cmd = sys.argv[1].lower()
    idx_file = sys.argv[2]

    if cmd == "create":
        if len(sys.argv) != 3:
            usage()
            return 1
        return cmd_create(idx_file)

    if cmd == "insert":
        if len(sys.argv) != 5:
            usage()
            return 1
        try:
            key = int(sys.argv[3])
            value = int(sys.argv[4])
        except:
            err("key/value must be integers")
            return 1
        return cmd_insert(idx_file, key, value)

    if cmd == "search":
        if len(sys.argv) != 4:
            usage()
            return 1
        try:
            key = int(sys.argv[3])
        except:
            err("key must be an integer")
            return 1
        return cmd_search(idx_file, key)

    if cmd == "load":
        if len(sys.argv) != 4:
            usage()
            return 1
        csv_file = sys.argv[3]
        return cmd_load(idx_file, csv_file)

    if cmd == "print":
        if len(sys.argv) != 3:
            usage()
            return 1
        return cmd_print(idx_file)

    if cmd == "extract":
        if len(sys.argv) != 4:
            usage()
            return 1
        out_csv = sys.argv[3]
        return cmd_extract(idx_file, out_csv)

    err("invalid command")
    usage()
    return 1


if __name__ == "__main__":
    raise SystemExit(main())
