import struct
import os
import time

PAGE_SIZE = 4096

def read_page(heap_path: str, page_id: int, page_size: int, record_format: str) -> list[tuple]:
    record_size = struct.calcsize(record_format)
    records = []

    with open(heap_path, 'rb') as f:
        f.seek(page_id * page_size)
        page_data = f.read(page_size)

        if not page_data:
            return records

    for i in range(0, len(page_data), record_size):
        record_data = page_data[i:i + record_size]

        if len(record_data) < record_size:
            break

        record_tuple = struct.unpack(record_format, record_data)
        cleaned_record = []
        for field in record_tuple:
            if isinstance(field, bytes):
                cleaned_record.append(field.decode('utf-8').rstrip('\x00'))
            else:
                cleaned_record.append(field)

        records.append(tuple(cleaned_record))

    return records

def write_page(heap_path: str, page_id: int, records: list[tuple], record_format: str, page_size: int):
    record_size = struct.calcsize(record_format)
    max_records_page = page_size // record_size
    mode = 'r+b' if os.path.exists(heap_path) else 'wb'

    if len(records) > max_records_page:
        raise ValueError(f"Too many records for a single page. Max records per page: {max_records_page}")

    page_buffer = bytearray(page_size)
    offset = 0
    for record in records:
        encoded_record = tuple(
            item.encode('utf-8').ljust(record_size, b'\x00') if isinstance(item, str) else item
            for item in record
        )
        struct.pack_into(record_format, page_buffer, offset, *encoded_record)
        offset += record_size

    with open(heap_path, mode) as f:
        f.seek(page_id * page_size)
        f.write(page_buffer)


def count_pages(heap_path: str, page_size: int) -> int:
    if not os.path.exists(heap_path):
        return 0
    file_size=os.path.getsize(heap_path)

    return file_size//page_size


metrics = {}

def partition_data(heap_path: str, page_size: int, buffer_size: int, group_key: str) -> list[str]:
    start = time.time()

    record_format = 'i4s10s10s'
    num_pages = count_pages(heap_path, page_size)

    B = buffer_size // page_size
    k = B - 1

    partitions = [f"partition_{i}.bin" for i in range(k)]

    metrics['pages_read_phase1'] = 0
    metrics['pages_written_phase1'] = 0

    for p in partitions:
        open(p, 'wb').close()

    for page_id in range(num_pages):
        records = read_page(heap_path, page_id, page_size, record_format)
        metrics['pages_read_phase1'] += 1

        buffers = [[] for _ in range(k)]

        for record in records:
            from_date = record[2]
            hash_val = hash(from_date) % k
            buffers[hash_val].append(record)

        for i in range(k):
            if buffers[i]:
                part_path = partitions[i]
                part_page_id = count_pages(part_path, page_size)

                write_page(part_path, part_page_id, buffers[i], record_format, page_size)
                metrics['pages_written_phase1'] += 1

    metrics['time_phase1_sec'] = time.time() - start

    return partitions


def aggregate_partitions(partition_paths: list[str], page_size: int, buffer_size: int, group_key: str) -> dict:
    start = time.time()

    record_format = 'i4s10s10s'
    result = {}

    metrics['pages_read_phase2'] = 0

    for path in partition_paths:
        num_pages = count_pages(path, page_size)

        local_hash = {}

        for page_id in range(num_pages):
            records = read_page(path, page_id, page_size, record_format)
            metrics['pages_read_phase2'] += 1

            for record in records:
                from_date = record[2]

                if from_date not in local_hash:
                    local_hash[from_date] = 0
                local_hash[from_date] += 1

        for key, value in local_hash.items():
            if key not in result:
                result[key] = 0
            result[key] += value

    metrics['time_phase2_sec'] = time.time() - start
    return result

def external_hash_group_by(heap_path: str, page_size: int, buffer_size: int, group_key: str) -> dict:

    total_start = time.time()

    partitions = partition_data(heap_path, page_size, buffer_size, group_key)
    result = aggregate_partitions(partitions, page_size, buffer_size, group_key)

    total_end = time.time()

    total_pages_read = metrics.get('pages_read_phase1', 0) + metrics.get('pages_read_phase2', 0)

    return {
        'result': result,
        'partitions_created': len(partitions),
        'pages_read': total_pages_read,
        'pages_written': metrics.get('pages_written_phase1', 0),
        'time_phase1_sec': metrics.get('time_phase1_sec', 0),
        'time_phase2_sec': metrics.get('time_phase2_sec', 0),
        'time_total_sec': total_end - total_start
    }

if __name__ == '__main__':

    BUFFER_SIZE = PAGE_SIZE * 5

    result = external_hash_group_by(
        "department_employee.bin",
        PAGE_SIZE,
        BUFFER_SIZE,
        "from_date"
    )

    print("\n=== RESULTADO GROUP BY ===")
    for k, v in list(result['result'].items())[:10]:
        print(k, v)

    print("\n=== MÉTRICAS ===")
    for key, value in result.items():
        print(key, ":", value)