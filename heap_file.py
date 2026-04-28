import struct
import os
import csv
import re

PAGE_SIZE=4096

def export_to_heap(csv_path: str, heap_path: str, record_format: str, page_size: int) -> None:

    record_size=struct.calcsize(record_format)
    max_records_page=page_size//record_size

    with open(heap_path, 'wb') as f_out:
        pass

    with open(csv_path, 'r') as f_in:
        csv_file=csv.reader(f_in)
        #next(csv_file, None) # Si el CSV tiene encabezado, descomenta esta línea para saltarlo

        list_records=[]
        for row in csv_file:

            if "department_employee" in csv_path:
                record = (
                    int(row[0]), # employee_id
                    row[1].encode('utf-8').ljust(4, b'\x00'), # department_id
                    row[3].encode('utf-8').ljust(10, b'\x00'), #from_date
                    row[4].encode('utf-8').ljust(10, b'\x00'), #to_date
                )
            else:
                record = (
                    int(row[0]), # employee_id
                    row[1].encode('utf-8').ljust(10, b'\x00'), # birth_date
                    row[2].encode('utf-8').ljust(10, b'\x00'), # name
                    row[3].encode('utf-8').ljust(10, b'\x00'), # last_name
                    row[4].encode('utf-8').ljust(1, b'\x00'), # gender
                    row[5].encode('utf-8').ljust(10, b'\x00') # hire_date

                )
            list_records.append(record)

            if len(list_records) == max_records_page:
                page_id=count_pages(heap_path, page_size)
                write_page(heap_path, page_id, list_records, record_format, page_size)
                list_records=[]
        
        if list_records:
            page_id=count_pages(heap_path, page_size)
            write_page(heap_path, page_id, list_records, record_format, page_size)

    print(f"Exported {len(list_records)}.")

def read_page(heap_path: str, page_id: int, page_size: int, record_format: str) -> list[tuple]:
    record_size=struct.calcsize(record_format)
    records=[]

    with open(heap_path, 'rb') as f:
        f.seek(page_id*page_size)
        page_data=f.read(page_size)

        if not page_data:
            return records
    
    for i in range(0, len(page_data), record_size):
        record_data=page_data[i:i+record_size]

        if len(record_data) < record_size:
            break

        record_tuple=struct.unpack(record_format, record_data)
        cleaned_record = []
        for field in record_tuple:
            if isinstance(field, bytes):
                cleaned_record.append(field.decode('utf-8').rstrip('\x00'))
            else:
                cleaned_record.append(field)

        records.append(tuple(cleaned_record))

    return records

def write_page(heap_path: str, page_id: int, records: list[tuple], record_format: str, page_size: int):

    record_size=struct.calcsize(record_format)
    max_records_page=page_size//record_size
    mode = 'r+b' if os.path.exists(heap_path) else 'wb'
    
    if len(records) > max_records_page:
        raise ValueError(f"Too many records for a single page. Max records per page: {max_records_page}")
    
    page_buffer = bytearray(page_size)
    offset=0
    for record in records:
        encoded_record=tuple(
            item.encode('utf-8').ljust(record_size, b'\x00') if isinstance(item, str) else item
            for item in record
        )
        struct.pack_into(record_format, page_buffer, offset, *encoded_record)
        offset+=record_size

    with open(heap_path, mode) as f:
        f.seek(page_id*page_size)
        f.write(page_buffer)

def count_pages(heap_path: str, page_size: int) -> int:
    if not os.path.exists(heap_path):
        return 0
    file_size=os.path.getsize(heap_path)

    return file_size//page_size


if __name__ == '__main__':
    os.makedirs('data', exist_ok=True)

    # ---------------------------------------------------------
    # PRUEBA 2: employee
    # ---------------------------------------------------------
    print("=== PRUEBA 2: Employee ===")
    emp_csv = 'data/employee.csv'
    emp_bin = 'employee.bin'
    emp_format = 'i10s10s10s1s10s' # int, string(10), string(10), string(10), char(1), string(10)
    
    if os.path.exists(emp_csv):
        export_to_heap(emp_csv, emp_bin, emp_format, PAGE_SIZE)
        
        num_pages = count_pages(emp_bin, PAGE_SIZE)
        print(f"Total de páginas en el archivo binario: {num_pages}")
        
        print("\nLeyendo los primeros 5 registros de la Página 0:")
        emp_records = read_page(emp_bin, 0, PAGE_SIZE, emp_format)
        for r in emp_records[:5]:
            print(r)
    else:
        print(f"⚠️ Error: No se encontró el archivo '{emp_csv}'. ¡Asegúrate de crearlo!")

