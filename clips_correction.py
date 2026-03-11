import pandas as pd
import os

# --- CONFIGURACIÓN DE RUTAS ---
path_movieclips = r"D:\scripts_2\scripts\movieclips.xlsx"
base_results_path = r"D:\Results"
output_path = r"D:\scripts_2\scripts\movieclips_analisis_final.xlsx"

def clean_time(value):
    """Convierte '0:06:50' o '11,387' a float (segundos)."""
    if pd.isna(value) or value == "":
        return 0.0
    
    val_str = str(value).replace(',', '.').strip()
    
    if ':' in val_str:
        parts = val_str.split(':')
        try:
            if len(parts) == 3: # H:M:S
                return float(parts[0]) * 3600 + float(parts[1]) * 60 + float(parts[2])
            elif len(parts) == 2: # M:S
                return float(parts[0]) * 60 + float(parts[1])
        except ValueError:
            return 0.0
    
    try:
        return float(val_str)
    except ValueError:
        return 0.0

# 1. Cargar y preparar Movieclips
print(">>> Leyendo movieclips.xlsx...")
df_main = pd.read_excel(path_movieclips)

df_main['start_sec'] = df_main['start'].apply(clean_time)
df_main['end_sec'] = df_main['end'].apply(clean_time)
df_main['clip_duration'] = df_main['end_sec'] - df_main['start_sec']
df_main['clip'] = df_main['clip_id'].str.replace('.mp4', '', regex=False)
df_main['trans_last_end'] = 0.0

# 2. Procesar transcripciones por película
df_main['movie_id'] = df_main['clip'].str.split('_').str[0]
movies = df_main['movie_id'].unique()

for movie in movies:
    file_path = os.path.join(base_results_path, movie, f"{movie}_transcriptions.xlsx")
    
    if os.path.exists(file_path):
        print(f"    Procesando: {movie}")
        try:
            df_trans = pd.read_excel(file_path)
            mask_movie = df_main['movie_id'] == movie
            indices = df_main[mask_movie].index
            
            for idx in indices:
                c_name = df_main.at[idx, 'clip']
                clip_data = df_trans[df_trans['clip'] == c_name]
                
                if not clip_data.empty:
                    last_val = clip_data['end'].iloc[-1]
                    df_main.at[idx, 'trans_last_end'] = clean_time(last_val)
        except Exception as e:
            print(f"    [!] Error leyendo {movie}: {e}")
    else:
        print(f"    [!] Archivo no encontrado: {file_path}")

# 3. Cálculo de diferencia y Alerta (> 30 seg)
df_main['diff'] = (df_main['clip_duration'] - df_main['trans_last_end']).abs()

# Creamos la columna de alerta
df_main['Alerta'] = df_main['diff'].apply(lambda x: 'REVISAR' if x > 30 else 'OK')

# 4. Guardar resultado
cols_finales = [
    'clip_id', 'clip', 'start', 'end', 'clip_duration', 
    'trans_last_end', 'diff', 'Alerta'
]

df_main[cols_finales].to_excel(output_path, index=False)

print("-" * 30)
print(f"PROCESO COMPLETADO")
print(f"Archivo: {output_path}")
print(f"Clips para revisar: {len(df_main[df_main['Alerta'] == 'REVISAR'])}")
print("-" * 30)