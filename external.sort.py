import os
import heapq
import math
import struct
from heap_file import read_page, write_page, count_pages
import time
import shutil

def generate_runs(heap_path: str, page_size: int, buffer_size: int, sort_key: str, record_format: str) -> list[str]:
    
    B=buffer_size//page_size
    total_pages=count_pages(heap_path, page_size)
    
    if total_pages == 0:
        print("No data to sort.")
        return []

    esquema_employee={'id':0,'birth_date':1,'first_name':2,'last_name':3,'gender':4,'hire_date':5}

    if sort_key not in esquema_employee:
        raise ValueError(f"Invalid sort key: {sort_key}. Valid keys are: {list(esquema_employee.keys())}")
    
    key_index=esquema_employee[sort_key]

    num_rums=math.ceil(total_pages/B)
    run_paths=[]

    record_size=struct.calcsize(record_format)
    max_records_page=page_size//record_size

    for run_id in range(num_rums):
        records_in_ram=[]

        start_page=run_id*B
        end_page=min(start_page+B, total_pages)
        
        for page_id in range(start_page, end_page):
            records=read_page(heap_path, page_id, page_size, record_format)
            records_in_ram.extend(records)
        
        if not records_in_ram:
            print(f"No records found in run {run_id}. Skipping.")
            break
        
        records_in_ram=[r for r in records_in_ram if r[3]!='']
        records_in_ram.sort(key=lambda x: x[key_index])

        run_path=f"data/run_{run_id}.bin"
        run_paths.append(run_path)

        with open(run_path, 'wb'):
            pass
        
        run_page_id=0
        for i in range(0, len(records_in_ram), max_records_page):
            page_records=records_in_ram[i:i+max_records_page]
            write_page(run_path, run_page_id, page_records, record_format, page_size)
            run_page_id+=1
    
    return run_paths

def multiway_merge(run_paths: list[str], output_path: str, page_size: int, buffer_size: int, sort_key: str, record_format: str) -> tuple[int, int]:
    
    B=buffer_size//page_size
    k=len(run_paths)

    if k > B-1:
        print(f"Warning: Number of runs ({k}) exceeds buffer capacity for merging (B-1={B-1}). Performance may be degraded.")
        return 0, 0

    esquema_employee={'id':0,'birth_date':1,'first_name':2,'last_name':3,'gender':4,'hire_date':5}
    key_idx=esquema_employee[sort_key]

    record_size=struct.calcsize(record_format)
    max_records_page=page_size//record_size

    pages_read=0
    pages_written=0

    with open(output_path, 'wb') as f_out:
        pass

    output_buffer=[]
    output_page_id=0

    input_buffer={i: [] for i in range(k)}
    run_current_page={i: 0 for i in range(k)}
    run_total_pages={i: count_pages(run_paths[i], page_size) for i in range(k)}

    min_heap=[]

    for run_id in range(k):
        if run_total_pages[run_id] > 0:
            input_buffer[run_id]=read_page(run_paths[run_id], run_current_page[run_id], page_size, record_format)
            run_current_page[run_id]+=1
            pages_read+=1

            if input_buffer[run_id]:
                record=input_buffer[run_id].pop(0)
                sort_value=record[key_idx]
                heapq.heappush(min_heap, (sort_value, run_id, record))

    while min_heap:
        sort_value, run_id, record=heapq.heappop(min_heap)

        output_buffer.append(record)

        if len(output_buffer) == max_records_page:
            write_page(output_path, output_page_id, output_buffer, record_format, page_size)
            output_buffer=[]
            output_page_id+=1
            pages_written+=1
        
        if not input_buffer[run_id]:
            if run_current_page[run_id] < run_total_pages[run_id]:
                input_buffer[run_id]=read_page(run_paths[run_id], run_current_page[run_id], page_size, record_format)
                run_current_page[run_id]+=1
                pages_read+=1
        
        if input_buffer[run_id]:
            next_record=input_buffer[run_id].pop(0)
            next_sort_value=next_record[key_idx]
            heapq.heappush(min_heap, (next_sort_value, run_id, next_record))
    
    if output_buffer:
        write_page(output_path, output_page_id, output_buffer, record_format, page_size)
        pages_written+=1
    

    return pages_read, pages_written

def multipass_merge(run_paths: list[str], final_output_path: str, page_size: int, buffer_size: int, sort_key: str, record_format: str) -> tuple[int, int]:
    
    B=buffer_size//page_size
    max_inputs=B-1

    total_pages_read=0
    total_pages_written=0
    
    current_runs=run_paths
    pass_level=1

    if len(current_runs)==1:
        print("Only one run generated. Renaming to final output.")
        shutil.copy(current_runs[0], final_output_path)
        os.remove(current_runs[0])
        return total_pages_read, total_pages_written+1
    
    while (len(current_runs) > 1):
        print(f"Pass {pass_level}: Merging {len(current_runs)} runs...")
        next_runs=[]

        is_final_pass=(len(current_runs) <= max_inputs)

        for i in range(0, len(current_runs), max_inputs):
            runs_to_merge=current_runs[i:i+max_inputs]

            if is_final_pass:
                output_run_path=final_output_path
            else:
                output_run_path=f"data/temp_pass{pass_level}_part{i}.bin"

            pages_read, pages_written=multiway_merge(runs_to_merge, output_run_path, page_size, buffer_size, sort_key, record_format)
            total_pages_read+=pages_read
            total_pages_written+=pages_written
            next_runs.append(output_run_path)

            for old_run in runs_to_merge:
                if os.path.exists(old_run):
                    os.remove(old_run)
        
        current_runs=next_runs
        pass_level+=1
    
    print(f"Total pages read: {total_pages_read}, Total pages written: {total_pages_written}")
    print(f"Total fusion: {pass_level-1} passes.")

    return total_pages_read, total_pages_written

def external_sort(heap_path: str, output_path: str, page_size:int, buffer_size: int, sort_key: str, record_format: str) -> dict:
    
    time_start=time.time()

    print("Fase 1: Generating sorted runs...")
    run_paths=generate_runs(heap_path, page_size, buffer_size, sort_key, record_format)

    time_end_phase1=time.time()
    time_phase1_sec=time_end_phase1-time_start

    if not run_paths:
        print("No runs generated. Exiting.")
        return {
            "pages_read": 0,
            "pages_written": 0,
            "time_phase1_sec": time_phase1_sec,
            "time_phase2_sec": 0,
            "total_time_sec": time_phase1_sec
        }
    
    print(f"Generated {len(run_paths)} runs in {time_phase1_sec:.2f} seconds.")

    total_original_pages=count_pages(heap_path, page_size)
    pages_read_phase1=total_original_pages
    pages_written_phase1=total_original_pages

    print("Fase 2: Multi-pass merging...")
    time_start_phase2=time.time()

    pages_read_phase2,pages_write_phase2=multipass_merge(run_paths, output_path, page_size,buffer_size, sort_key, record_format)

    time_end_phase2=time.time()
    time_phase2_sec=time_end_phase2-time_start_phase2

    time_end_total=time.time()
    time_total_sec=time_end_total-time_start

    print("External sort completed.")

    return {
        'runs_generated': len(run_paths),
        'pages_read':pages_read_phase1+pages_read_phase2,
        'pages_written':pages_written_phase1+pages_write_phase2,
        'time_phase1_sec': time_phase1_sec,
        'time_phase2_sec': time_phase2_sec,
        'total_time_sec': time_total_sec
    }

if __name__ == '__main__':
    PAGE_SIZE = 4096

    BUFFER_SIZE_BASE = 1024*64 # 64 KB de buffer para permitir más runs en memoria y reducir el número de pasadas

    resultados='resultados.txt'
    input_heap = 'employee.bin'
    output_heap = 'data/employee_sorted.bin'
    record_fmt = 'i10s10s10s1s10s'
    key_to_sort = 'hire_date'

    with open(resultados, 'w') as f:
        pass

    # Verificamos que el archivo base exista
    if not os.path.exists(input_heap):
        print(f"Error: El archivo {input_heap} no existe. Ejecuta heap_file.py primero.")
    else:

        for i in range(1,4):
            BUFFER_SIZE=BUFFER_SIZE_BASE*i
            print(f"\n=== EJECUTANDO EXTERNAL SORT CON BUFFER_SIZE={BUFFER_SIZE} bytes ===")

            metricas = external_sort(
                heap_path=input_heap,
                output_path=output_heap,
                page_size=PAGE_SIZE,
                buffer_size=BUFFER_SIZE,
                sort_key=key_to_sort,
                record_format=record_fmt
            )
            
            print("\n--- MÉTRICAS FINALES ---")
            for key, value in metricas.items():
                print(f"{key}: {value}")

            with open(resultados, 'a') as f:
                f.write(f"Metricas del External Sort con BUFFER_SIZE={BUFFER_SIZE}:\n")
                for key, value in metricas.items():
                    f.write(f"{key}: {value}\n")
                f.write("\n\n")
                
            # 3. Verificación visual rápida del archivo ordenado
            print("\n--- VERIFICACIÓN: Primeros 5 registros ordenados ---")
            if os.path.exists(output_heap):
                from heap_file import read_page
                # Leemos la primera página del archivo final
                sorted_records = read_page(output_heap, 0, PAGE_SIZE, record_fmt)
                for r in sorted_records[:30]:
                    print(r)