import pdfplumber
import re
import statistics
import json
import os
import traceback

# Variable global para la ruta
RUTA_CONFIG_COMPARTIDA = os.path.dirname(os.path.abspath(__file__)) 

def configurar_ruta_compartida(nueva_ruta):
    global RUTA_CONFIG_COMPARTIDA
    if nueva_ruta and os.path.exists(nueva_ruta):
        RUTA_CONFIG_COMPARTIDA = nueva_ruta

def cargar_templates():
    archivo_templates = os.path.join(RUTA_CONFIG_COMPARTIDA, "templates.json")
    lista_templates = []
    
    if os.path.exists(archivo_templates):
        try:
            with open(archivo_templates, "r", encoding="utf-8") as f:
                lista_templates = json.load(f)
        except Exception as e:
            print(f"[ERROR] No se pudo leer templates.json: {e}")
    else:
        # Si no existe, retornamos lista vacía (o podrías agregar lógica de respaldo)
        print(f"[AVISO] No se encontró templates.json en: {archivo_templates}")
            
    return lista_templates

# ==========================================
# UTILIDADES
# ==========================================
def limpiar_numero(texto):
    if not texto: return None
    texto_str = str(texto).strip()
    
    # 1. Soporte Notación Científica (Prioridad): Detecta 1.2E-3, -5e+2 antes de limpiar letras
    match_sci = re.search(r'([+-]?\d+(?:[.,]\d+)?[eE][+-]?\d+)', texto_str)
    if match_sci:
        try: return float(match_sci.group(1).replace(',', '.'))
        except: pass

    # 2. Limpieza Robusta (OCR): Elimina todo excepto dígitos, puntos, comas y signos
    # Elimina espacios internos (ej: "1 000" -> "1000")
    texto_limpio = re.sub(r'[^\d.,+-]', '', texto_str)

    if not texto_limpio: return None
    
    # 3. Normalización de separadores y corrección de errores OCR (ej: "1..5")
    texto_limpio = texto_limpio.replace('..', '.').replace(',,', ',')

    if ',' in texto_limpio and '.' in texto_limpio:
        texto_limpio = texto_limpio.replace(',', '') 
    elif ',' in texto_limpio:
        # Si hay múltiples comas (1,000,000) es miles, si hay una (1,5) asumimos decimal
        if texto_limpio.count(',') > 1: texto_limpio = texto_limpio.replace(',', '')
        else: texto_limpio = texto_limpio.replace(',', '.') 

    try: return float(texto_limpio)
    except: return None

def limpiar_valor(texto):
    if not texto: return ""
    lines = texto.split('\n')
    val = ""
    for line in lines:
        val = line.strip()
        if len(val) > 1: return val.strip(' :.,')
    return ""

# --- NUEVO: Lista de palabras clave para detener la lectura de un valor ---
COMMON_HEADERS_STOPWORDS = [
    "Marca", "Brand", "Modelo", "Model", "Nº de Serie", "Serie", "Serial", "No. Serie",
    "Código", "Code", "ID", "Identificación", "Fecha", "Date", 
    "Solicitante", "Customer", "Cliente", "Dirección", "Address", 
    "Instrumento", "Instrument", "Equipo", "Description", "Item",
    "Certificado", "Certificate", "Expediente", "Página", "Page",
    "Alcance", "Range", "Resolución", "Resolution", "Procedencia",
    "Lugar", "Place", "Método", "Method", "Condiciones", "Trazabilidad"
]

def extraer_valor_inteligente(texto_completo, keyword_match_end):
    """Corta el texto cuando encuentra la siguiente etiqueta conocida (ej: corta la Marca cuando ve 'Modelo:')"""
    subtexto = texto_completo[keyword_match_end:].strip()
    subtexto = re.sub(r'^[:\s]+', '', subtexto) # Quitar : iniciales
    
    min_idx = len(subtexto)
    for sw in COMMON_HEADERS_STOPWORDS:
        # Busca la stopword seguida de : o espacio (para no cortar palabras compuestas)
        pattern = r'(?:^|\s)' + re.escape(sw) + r'(?:[:\s]|$)'
        match = re.search(pattern, subtexto, re.IGNORECASE)
        if match:
            if match.start() < min_idx:
                min_idx = match.start()
                
    valor = subtexto[:min_idx].strip(" :.,;-")
    return valor.split('\n')[0].strip() # Por seguridad tomamos la primera línea resultante

def obtener_dato_universal(page, lines, keywords, modo_vertical=False):
    tables = page.extract_tables()
    for table in tables:
        for row in table:
            row_str = [str(c or "").strip() for c in row]
            for c_idx, cell in enumerate(row_str):
                for k in keywords:
                    if k.lower() in cell.lower():
                        # 1. Intentar extracción inteligente en la misma celda
                        match = re.search(r'\b'+re.escape(k)+r'[:\s]*', cell, re.IGNORECASE)
                        if match:
                            val = extraer_valor_inteligente(cell, match.end())
                            if val: return val
                        
                        # 2. Si falla, mirar celda de la derecha
                        if c_idx+1 < len(row_str): return limpiar_valor(row_str[c_idx+1])

    for line in lines:
        for k in keywords:
            if k.lower() in line.lower():
                match = re.search(r'\b'+re.escape(k)+r'[:\s]*', line, re.IGNORECASE)
                if match: return extraer_valor_inteligente(line, match.end())
    return ""

# ==========================================
# LÓGICA TABLAS (CON DEBUG INTEGRADO)
# ==========================================
def unificar_encabezado(table, filas_a_unir=15):
    if not table: return []
    filas = table[:filas_a_unir]
    num_cols = len(filas[0])
    header_unificado = [""] * num_cols
    for row in filas:
        if not row: continue
        limit = min(len(row), num_cols)
        for i in range(limit):
            txt = str(row[i] or "").strip()
            if txt: header_unificado[i] += " " + txt
    return [h.strip().replace("\n", " ").lower() for h in header_unificado]

def identificar_columnas_en_header(header_unificado, config_columnas):
    mapa = {}
    indices_usados = []
    claves = [k for k in ["error", "referencia", "lectura", "tolerancia", "incertidumbre", "max", "min"] if k in config_columnas]
    for k in config_columnas: 
        if k not in claves: claves.append(k)
    for tipo_dato in claves:
        posibles_nombres = config_columnas.get(tipo_dato, [])
        indice_encontrado = -1
        for nombre in posibles_nombres:
            for idx, celda_texto in enumerate(header_unificado):
                if idx in indices_usados: continue
                if nombre.lower() in celda_texto:
                    indice_encontrado = idx; break
            if indice_encontrado != -1: break
        mapa[tipo_dato] = indice_encontrado
        if indice_encontrado != -1: indices_usados.append(indice_encontrado)
    return mapa

def procesar_tabla_segun_config(table, templates, contador_inicial=1, indices_forzados=None, config_forzada=None):
    config_activa = None
    indices = {}
    row_start_idx = 0

    if indices_forzados and config_forzada:
        indices = indices_forzados; config_activa = config_forzada; row_start_idx = 0 
    else:
        header_unificado = unificar_encabezado(table, filas_a_unir=15)
        
        # --- DEBUG: Imprimir encabezado para facilitar creación de plantillas ---
        if any(h.strip() for h in header_unificado):
            print(f"[DEBUG] Encabezado detectado: {header_unificado}")
            
        mejor_puntaje = 0
        mejor_config = None
        mejor_indices = None
        for config in templates:
            indices_temp = identificar_columnas_en_header(header_unificado, config["columnas"])
            cumple = True
            for obl in config.get("obligatorias", []):
                if indices_temp.get(obl) == -1: cumple = False; break
            if cumple:
                puntaje = sum(1 for k, v in indices_temp.items() if v != -1)
                if puntaje > mejor_puntaje:
                    mejor_puntaje = puntaje; mejor_config = config; mejor_indices = indices_temp
        
        if mejor_config:
            # --- AUTO-TRANSPOSICIÓN: Si Ref y Lec/Err caen en la misma columna (y no es -1), la tabla está invertida ---
            idx_ref = mejor_indices.get("referencia", -1)
            idx_lec = mejor_indices.get("lectura", -1)
            idx_err = mejor_indices.get("error", -1)
            
            # Contar cuántas columnas clave caen en el índice 0 (o en el mismo índice > -1)
            cols_clave = [idx_ref, idx_lec, idx_err]
            cols_validas = [c for c in cols_clave if c != -1]
            
            if len(cols_validas) >= 2 and len(set(cols_validas)) == 1:
                print(f"[INFO] Tabla transpuesta detectada en plantilla '{mejor_config['nombre']}'. Invirtiendo...")
                # Normalizar longitud de filas para poder transponer
                max_len = max(len(r) for r in table)
                table_norm = [r + [None]*(max_len-len(r)) for r in table]
                # Transponer (Filas <-> Columnas)
                table = list(map(list, zip(*table_norm)))
                # Recalcular encabezados e índices con la tabla girada
                header_unificado = unificar_encabezado(table, filas_a_unir=15)
                mejor_indices = identificar_columnas_en_header(header_unificado, mejor_config["columnas"])
            
            config_activa = mejor_config; indices = mejor_indices; found_start = False
            for i, row in enumerate(table[:12]):
                row_txt = "".join([str(c or "") for c in row]).lower()
                if any(x in row_txt for x in ["valor de prueba", "masa convencional", "lectura", "reading"]): continue
                idx_ref = indices.get("referencia", -1)
                if idx_ref != -1 and idx_ref < len(row):
                    if re.search(r'\d', str(row[idx_ref] or "")): row_start_idx = i - 1; found_start = True; break
            if not found_start: row_start_idx = 5

    if config_activa:
        puntos = []
        unidad_principal = ""
        unidad_incertidumbre = ""
        unidad_tolerancia = ""
        local_count = contador_inicial
        
        # --- [NUEVO] DETECCIÓN AUTOMÁTICA DE UNIDADES ---
        idx_ref = indices.get("referencia", -1)
        idx_lec = indices.get("lectura", -1)
        idx_unc = indices.get("incertidumbre", -1)
        idx_tol = indices.get("tolerancia", -1)
        unidades_ok = ["mg", "g", "kg", "°c", "%hr", "ml", "l", "μg", "v", "mv"]

        # 1. Buscar en las filas del encabezado (incluyendo la fila de unidades)
        for r_idx in range(row_start_idx + 1):
            if r_idx >= len(table): break
            fila_h = table[r_idx]
            
            def find_unit(text):
                if not text: return None
                text = text.lower()
                for u in unidades_ok:
                    # Busca la unidad como palabra completa (evita encontrar 'g' en 'kg')
                    if re.search(r'(?:^|[^\w])' + re.escape(u) + r'(?:$|[^\w])', text):
                        return u
                return None
            
            # Unidad de Referencia
            if idx_ref != -1 and idx_ref < len(fila_h):
                u = find_unit(str(fila_h[idx_ref]))
                if u: unidad_principal = u
            
            # Si no hay unidad en referencia, buscar en lectura (ej: "I g")
            if not unidad_principal and idx_lec != -1 and idx_lec < len(fila_h):
                u = find_unit(str(fila_h[idx_lec]))
                if u: unidad_principal = u
            
            # Unidad de Tolerancia
            if idx_tol != -1 and idx_tol < len(fila_h):
                u = find_unit(str(fila_h[idx_tol]))
                if u: unidad_tolerancia = u
            
            # Unidad de Incertidumbre
            if idx_unc != -1 and idx_unc < len(fila_h):
                u = find_unit(str(fila_h[idx_unc]))
                if u: unidad_incertidumbre = u
        
        print(f"\n>>>> PLANTILLA: {config_activa['nombre']} | Unidades: Ref={unidad_principal} / Tol={unidad_tolerancia} / Inc={unidad_incertidumbre} <<<<")
        
        for i, row in enumerate(table):
            if i <= row_start_idx: continue 
            if not row or len(row) < 2: continue
            try:
                idx_ref = indices.get("referencia", -1)
                raw_ref = row[idx_ref] if idx_ref != -1 and len(row) > idx_ref else None
                if raw_ref is None or str(raw_ref).strip() == "": continue
                
                val_col_str = str(raw_ref).strip()
                val_lower = val_col_str.lower()
                
                # Filtros de basura
                if "locación" not in val_lower and len(val_lower) > 30 and re.search(r'\d', val_lower): continue
                if "promedio" in val_lower or "máximo" in val_lower: continue
                if re.match(r'^[a-zA-Z]+-[\d]+', val_col_str): continue

                numeros_encontrados = re.findall(r'[+±-]?\s*\d+(?:[.,]\d+)?', val_col_str)
                numeros_limpios = [limpiar_numero(n) for n in numeros_encontrados if limpiar_numero(n) is not None]
                if not numeros_limpios: continue

                val_p_calib = None
                val_p_leido = None
                val_err = None

                idx_lec = indices.get("lectura", -1)
                if idx_lec == -1: # Celda combinada
                    val_p_leido = numeros_limpios[0]
                    if len(numeros_limpios) >= 2: val_err = numeros_limpios[1]
                else:
                    raw_lec = row[idx_lec] if len(row) > idx_lec else None
                    val_p_leido = limpiar_numero(raw_lec)
                    val_p_calib = numeros_limpios[0]

                if config_activa.get("usar_consecutivo"): 
                    # Si vamos a usar consecutivo y no hay lectura detectada, 
                    # asumimos que el valor de referencia original es la lectura/carga de prueba
                    if val_p_leido is None and val_p_calib is not None:
                        val_p_leido = val_p_calib
                    val_p_calib = local_count
                
                idx_err = indices.get("error", -1)
                if idx_err != -1 and len(row) > idx_err: val_err = limpiar_numero(row[idx_err])

                idx_tol = indices.get("tolerancia", -1) 
                val_tol_row = limpiar_numero(row[idx_tol]) if idx_tol != -1 and len(row) > idx_tol else 0.0

                # --- CONVERSIÓN AUTOMÁTICA (mg -> g) ---
                if val_tol_row is not None:
                    if unidad_principal == "g" and unidad_tolerancia == "mg":
                        val_tol_row = val_tol_row / 1000.0
                    elif unidad_principal == "kg" and unidad_tolerancia == "g":
                        val_tol_row = val_tol_row / 1000.0

                idx_unc = indices.get("incertidumbre", -1)
                val_unc = limpiar_numero(row[idx_unc]) if idx_unc != -1 and len(row) > idx_unc else 0.0
                                
                idx_max = indices.get("max", -1)
                val_max = limpiar_numero(row[idx_max]) if idx_max != -1 and len(row) > idx_max else None
                idx_min = indices.get("min", -1)
                val_min = limpiar_numero(row[idx_min]) if idx_min != -1 and len(row) > idx_min else None

                puntos.append({
                    "id_interno": local_count, 
                    "puntos_calibracion": val_p_calib, 
                    "puntos_calibrados": val_p_leido,  
                    "unidad": unidad_principal, 
                    "sensor": "",   
                    "dato_certificado": val_err,       
                    "tolerancia": val_tol_row,
                    "incertidumbre": val_unc,
                    "unidad_t": unidad_incertidumbre,
                    "temp_max": val_max, "temp_min": val_min
                })
                local_count += 1
            except: continue

        return puntos, local_count, config_activa['nombre'], indices, config_activa
    return None, contador_inicial, None, None, None

def extraer_ecuaciones_especificas(page_text):
    res = {
        "ecuacion_error": "",
        "ecuacion_lectura": "",
        "ecuacion_incertidumbre": ""
    }
    if not page_text:
        return res

    # 1. Error: Busca y guarda "Eaprox(R) = ..." completo
    m_err = re.search(r'(E(?:aprox)?\s*\(R\)\s*=\s*[+\-]?\d+[,.]\d+E[+\-]\d+\s*R)', page_text)
    if m_err:
        res["ecuacion_error"] = m_err.group(1).strip()

    # 2. Lectura: Busca y guarda "Rcorregida = R + ..." completo
    m_lec = re.search(r'(R(?:corregida)?\s*=\s*R\s*[+\-]\s*\d+[,.]\d+E[+\-]\d+\s*R)', page_text)
    if m_lec:
        res["ecuacion_lectura"] = m_lec.group(1).strip()

    # 3. Incertidumbre: Busca y guarda "U(W*) = ..." completo
    m_inc = re.search(r'(U\(W\*\)\s*=\s*2\s*·\s*√\s*\([^)]+\))', page_text)
    if m_inc:
        res["ecuacion_incertidumbre"] = m_inc.group(1).strip()
        
    return res
# ==========================================
# LÓGICA TERMOREACTOR / ESTUFA (COMPLETA)
# ==========================================

def buscar_valor_prueba_y_tolerancia_sgs(page_text):
    regex = r'PARA LA TEMPERATURA DE[\s\S]{0,20}?([+-]?\s*\d+[.,]?\d*)\s*°?C\s*[±+]\s*(\d+[.,]?\d*)'
    match = re.search(regex, page_text, re.IGNORECASE)
    if match: return limpiar_numero(match.group(1)), limpiar_numero(match.group(2))
    
    vp = None; tol = None
    match_vp = re.search(r'(?:valor de prueba|test value|valor nominal|set point)[\s\S]{0,50}?[:\s]+([+-]?\s*[\d,.]+)', page_text, re.IGNORECASE)
    if match_vp: vp = limpiar_numero(match_vp.group(1))
    
    match_tol = re.search(r'(?:tolerancia.*cliente)[:\s]*[±+-]?\s*([\d,.]+)', page_text, re.IGNORECASE)
    if match_tol: tol = limpiar_numero(match_tol.group(1))
    return vp, tol

def buscar_resumen_tabla_en_texto(page_text):
    regex = r'^\s*([+-]?\s*\d+[.,]?\d*)\b.+?\b(\d+[.,]?\d*)\s+(?:Cumple|No Cumple|Pass|Fail|Complies|Does not)'
    lines = page_text.split('\n')
    for line in lines:
        match = re.search(regex, line, re.IGNORECASE)
        if match:
            vp = limpiar_numero(match.group(1))
            tol = limpiar_numero(match.group(2))
            if vp is not None and tol is not None:
                return vp, tol
    return None, None

def procesar_tabla_sgs_grande(table):
    datos = {}
    lista_s = []
    
    for row in table[:6]: 
        row_str = [str(c or "").strip() for c in row]
        temp_s = []
        for val in row_str:
            m = re.match(r'^S(\d+)$', val, re.IGNORECASE)
            if m: temp_s.append(int(m.group(1)))
        if len(temp_s) > 1: lista_s = temp_s; break
    
    if not lista_s: return {}

    row_max = None; row_min = None
    for row in table:
        if not row: continue
        first_cell = str(row[0] or "").lower()
        if "t. max" in first_cell or "t. máx" in first_cell or "máximo" in first_cell: row_max = row
        elif "t. min" in first_cell or "t. mín" in first_cell or "mínimo" in first_cell: row_min = row
            
    def extraer_numeros_fila(fila):
        nums = []
        if not fila: return []
        for cell in fila:
            val = limpiar_numero(cell)
            if val is not None: nums.append(val)
        return nums

    vals_max = extraer_numeros_fila(row_max)
    vals_min = extraer_numeros_fila(row_min)

    num_sensors = len(lista_s)
    if len(vals_max) == num_sensors + 1: vals_max = vals_max[1:]
    if len(vals_min) == num_sensors + 1: vals_min = vals_min[1:]

    for i in range(min(num_sensors, len(vals_max))):
        sid = lista_s[i]
        if sid not in datos: datos[sid] = {"max": None, "min": None}
        datos[sid]["max"] = vals_max[i]
        
    for i in range(min(num_sensors, len(vals_min))):
        sid = lista_s[i]
        if sid not in datos: datos[sid] = {"max": None, "min": None}
        datos[sid]["min"] = vals_min[i]
            
    return datos

def procesar_perfil_horizontal_simple(table):
    datos = {}
    lista_s = []
    for row in table[:6]:
        row_str = [str(c or "").strip() for c in row]
        temp_s = []
        for val in row_str:
            m = re.match(r'^S(\d+)$', val, re.IGNORECASE)
            if m: temp_s.append(int(m.group(1)))
        if len(temp_s) > 1: lista_s = temp_s; break
    if not lista_s: return {}
    row_max = None; row_min = None
    for row in table:
        if not row: continue
        txt = " ".join([str(c or "") for c in row]).lower()
        if "máximo" in txt or "maximo" in txt: row_max = row
        if "mínimo" in txt or "minimo" in txt: row_min = row
    def get_nums(r): return [limpiar_numero(x) for x in r if limpiar_numero(x) is not None]
    nums_max = get_nums(row_max) if row_max else []
    nums_min = get_nums(row_min) if row_min else []
    if len(nums_max) == len(lista_s) + 1: nums_max = nums_max[1:]
    if len(nums_min) == len(lista_s) + 1: nums_min = nums_min[1:]
    for i in range(min(len(lista_s), len(nums_max))):
        sid = lista_s[i]
        if sid not in datos: datos[sid] = {"max": None, "min": None}
        datos[sid]["max"] = nums_max[i]
    for i in range(min(len(lista_s), len(nums_min))):
        sid = lista_s[i]
        if sid not in datos: datos[sid] = {"max": None, "min": None}
        datos[sid]["min"] = nums_min[i]
    return datos

def buscar_sensores_en_texto(page_text, next_s_expected=1):
    datos = {}
    lines = page_text.split('\n')
    nums_max = []; nums_min = []
    regex = r'(\d+[.,]\d+)'
    for line in lines:
        if "máximo" in line.lower() or "maximo" in line.lower():
            found = [limpiar_numero(x) for x in re.findall(regex, line)]
            if len([x for x in found if x]) >= 2: nums_max = [x for x in found if x]
        if "mínimo" in line.lower() or "minimo" in line.lower():
            found = [limpiar_numero(x) for x in re.findall(regex, line)]
            if len([x for x in found if x]) >= 2: nums_min = [x for x in found if x]
    cnt = max(len(nums_max), len(nums_min))
    if cnt == 0: return {}, 0
    s_list = list(range(next_s_expected, next_s_expected + cnt))
    for i in range(min(len(s_list), len(nums_max))):
        sid = s_list[i]
        if sid not in datos: datos[sid] = {"max": None, "min": None}
        datos[sid]["max"] = nums_max[i]
    for i in range(min(len(s_list), len(nums_min))):
        sid = s_list[i]
        if sid not in datos: datos[sid] = {"max": None, "min": None}
        datos[sid]["min"] = nums_min[i]
    return datos, cnt

def procesar_perfil_vertical(table):
    res = {}
    for row in table:
        if not row or len(row) < 2: continue
        c0 = str(row[0] or "").lower(); c1 = str(row[1] or "")
        val = limpiar_numero(c1)
        if val is None and len(row) > 2: val = limpiar_numero(row[2])
        if val is not None:
            if "máximo" in c0 or "maximo" in c0: res["max"] = val
            elif "mínimo" in c0 or "minimo" in c0: res["min"] = val
    return res

def buscar_max_min_texto_simple(page_text):
    res = {}
    if not page_text: return res
    m_max = re.search(r'(?:máximo|maximo|maximum)\s*[:.]?\s*([\d,.]+)', page_text, re.IGNORECASE)
    if m_max: res["max"] = limpiar_numero(m_max.group(1))
    m_min = re.search(r'(?:mínimo|minimo|minimum)\s*[:.]?\s*([\d,.]+)', page_text, re.IGNORECASE)
    if m_min: res["min"] = limpiar_numero(m_min.group(1))
    return res

def procesar_tabla_resumen_sgs(table):
    vp = None; tol = None
    header_idx = -1; idx_vp = -1; idx_tol = -1
    for i, row in enumerate(table[:5]):
        row_lower = [str(c or "").lower() for c in row]
        if "valor de prueba" in row_lower or "test value" in row_lower:
            header_idx = i
            for j, cell in enumerate(row_lower):
                if "valor de prueba" in cell or "test value" in cell: idx_vp = j
                elif "tolerancia" in cell or "tolerance" in cell: idx_tol = j
            break
    if header_idx != -1 and idx_vp != -1 and idx_tol != -1:
        if header_idx + 1 < len(table):
            row = table[header_idx + 1]
            if len(row) > max(idx_vp, idx_tol):
                vp = limpiar_numero(row[idx_vp])
                tol = limpiar_numero(row[idx_tol])
    return vp, tol

# ==========================================
# FUNCIÓN PRINCIPAL
# ==========================================
def extraer_info_pdf(ruta_pdf, keywords_usuario=None, metodo_forzado="Auto", filtro_plantilla=None):
    kw = keywords_usuario if keywords_usuario else {}
    data = { "cabecera": {}, "puntos": [] }
    full_text_export = ""
    plantilla_detectada = "Ninguna"
    
    TEMPLATES_ACTUALES = cargar_templates()
    if filtro_plantilla and filtro_plantilla != "Automático":
        TEMPLATES_ACTUALES = [t for t in TEMPLATES_ACTUALES if t["nombre"] == filtro_plantilla]

    estado_actual = {"valor_prueba": None, "tolerancia": 0.0}
    modo_termoreactor_detectado = False
    buffer_puntos_termoreactor = []
    
    ecuaciones_finales = {
        "ecuacion_error": "",
        "ecuacion_lectura": "",
        "ecuacion_incertidumbre": ""
    }

    try:
        with pdfplumber.open(ruta_pdf) as pdf:
            # 1. Cabecera
            if len(pdf.pages) > 0:
                p1 = pdf.pages[0]; t1 = (p1.extract_text() or "").split('\n')
        
                data["cabecera"]["certificado_calibracion"] = obtener_dato_universal(p1, t1, kw.get("certificado_calibracion", ["Certificate of Calibration", "CERTIFICADO DE CALIBRACIÓN"]))
                data["cabecera"]["nombre_equipo"] = obtener_dato_universal(p1, t1, kw.get("nombre_equipo", ["Objeto", "Instrumento", "Item", "Equipo", "Description"]))
                data["cabecera"]["marca"] = obtener_dato_universal(p1, t1, kw.get("marca", ["Marca", "Brand"]))
                data["cabecera"]["modelo"] = obtener_dato_universal(p1, t1, kw.get("modelo", ["Modelo", "Model"]))
                data["cabecera"]["numero_serie"] = obtener_dato_universal(p1, t1, kw.get("numero_serie", ["Serie", "Serial"]))
                data["cabecera"]["codigo_equipo"] = obtener_dato_universal(p1, t1, kw.get("codigo_equipo", ["Identificación", "Código", "Codigo", "Code", "ID"]))
                
                # --- FALLBACK: Si no se encontró certificado, buscar patrones de N° (ej: N° CLC-...) ---
                if not data["cabecera"]["certificado_calibracion"]:
                    for line in t1[:40]: # Buscar en las primeras 40 líneas
                        # Evitar confundir con número de serie
                        if "serie" in line.lower() or "serial" in line.lower(): continue
                        # Busca N° seguido de código con guiones o barras (ej: CLC-2174-075-24)
                        m = re.search(r'(?:N°|No\.|Number)\s*([A-Z0-9]+(?:[-/][A-Z0-9]+)+)', line, re.IGNORECASE)
                        if m:
                            data["cabecera"]["certificado_calibracion"] = m.group(0)
                            break

                val_fecha = obtener_dato_universal(p1, t1, kw.get("fecha_calibracion", ["Fecha de Calibración"]))
                match_f = re.search(r"(\d{2,4}[-/]\d{1,2}[-/]\d{2,4})", str(val_fecha))
                if match_f: data["cabecera"]["fecha_calibracion"] = match_f.group(1)
                
                _, tol_global = buscar_valor_prueba_y_tolerancia_sgs(p1.extract_text() or "")
                # Prioridad a la tolerancia encontrada en texto plano si existe
                if tol_global: estado_actual["tolerancia"] = tol_global

            contador_global = 1
            next_s_expected = 1
            ultimo_indices = None; ultimo_config = None

            # 2. BARRIDO
            for i_pag, page in enumerate(pdf.pages):
                page_text = page.extract_text() or ""
                full_text_export += f"\n--- PAGINA {i_pag+1} ---\n{page_text}"
                tables = page.extract_tables()
                
                # A. ACTUALIZAR VP Y TOLERANCIA
                vp_res, tol_res = buscar_resumen_tabla_en_texto(page_text)
                if vp_res: estado_actual["valor_prueba"] = vp_res
                if tol_res: estado_actual["tolerancia"] = tol_res

                if not tol_res:
                    vp_pag, tol_pag = buscar_valor_prueba_y_tolerancia_sgs(page_text)
                    if vp_pag: estado_actual["valor_prueba"] = vp_pag
                    if tol_pag: estado_actual["tolerancia"] = tol_pag
                
                for table in tables:
                    vp_tbl, tol_tbl = procesar_tabla_resumen_sgs(table)
                    if vp_tbl: estado_actual["valor_prueba"] = vp_tbl
                    if tol_tbl: estado_actual["tolerancia"] = tol_tbl
                
                if not ecuaciones_finales["ecuacion_error"]:
                    encontradas = extraer_ecuaciones_especificas(page_text)
                    if encontradas["ecuacion_error"]:
                        ecuaciones_finales["ecuacion_error"] = encontradas["ecuacion_error"]
                    if encontradas["ecuacion_lectura"]:
                        ecuaciones_finales["ecuacion_lectura"] = encontradas["ecuacion_lectura"]
                    if encontradas["ecuacion_incertidumbre"]:
                        ecuaciones_finales["ecuacion_incertidumbre"] = encontradas["ecuacion_incertidumbre"]

                # B. SENSORES (TERMOREACTORES)
                sensores_pagina = {}
                for table in tables:
                    datos_sgs = procesar_tabla_sgs_grande(table)
                    if datos_sgs:
                        sensores_pagina.update(datos_sgs)
                        modo_termoreactor_detectado = True
                        
                if not sensores_pagina:
                    for table in tables:
                        datos_h = procesar_perfil_horizontal_simple(table)
                        if datos_h:
                            sensores_pagina.update(datos_h)
                            next_s_expected = max(datos_h.keys()) + 1
                            modo_termoreactor_detectado = True
                
                if not sensores_pagina:
                    datos_txt, cnt = buscar_sensores_en_texto(page_text, next_s_expected)
                    if datos_txt:
                        sensores_pagina.update(datos_txt)
                        next_s_expected += cnt
                        modo_termoreactor_detectado = True

                # C. GUARDAR PUNTOS TERMOREACTOR
                if sensores_pagina:
                    for sid in sorted(sensores_pagina.keys()):
                        info = sensores_pagina[sid]
                        punto = {
                            "puntos_calibracion": sid, 
                            "puntos_calibrados": estado_actual["valor_prueba"],
                            "unidad": "",   # <--- NUEVO
                            "sensor": "",   # <--- NUEVO
                            "dato_certificado": None,
                            "tolerancia": estado_actual["tolerancia"],
                            "temp_max": info.get("max"),
                            "temp_min": info.get("min")
                        }
                        buffer_puntos_termoreactor.append(punto)
                    continue 

                # D. TABLAS NORMALES (MASAS / AGITADORES)
                if not modo_termoreactor_detectado:
                    perfil_vert = buscar_max_min_texto_simple(page_text)
                    for table in tables:
                        pv = procesar_perfil_vertical(table)
                        if pv: perfil_vert.update(pv)
                    
                    for table in tables:
                        if procesar_perfil_vertical(table) and len(table)<6: continue
                        if procesar_tabla_sgs_grande(table): continue 
                        
                        puntos, nuevo_cont, nombre_tpl, indices_det, config_det = procesar_tabla_segun_config(
                            table, TEMPLATES_ACTUALES, contador_global
                        )
                        if puntos:
                            if perfil_vert:
                                for p in puntos:
                                    if not p["temp_max"]: p["temp_max"] = perfil_vert.get("max")
                                    if not p["temp_min"]: p["temp_min"] = perfil_vert.get("min")
                                    
                                    # --- TOLERANCIA FALLBACK: Si es 0, usar la global detectada ---
                                    if (p["tolerancia"] is None or p["tolerancia"] == 0) and estado_actual["tolerancia"]:
                                        p["tolerancia"] = estado_actual["tolerancia"]
                            data["puntos"].extend(puntos)
                            contador_global = nuevo_cont
                            ultimo_indices = indices_det; ultimo_config = config_det
                            plantilla_detectada = nombre_tpl
                        elif ultimo_indices and ultimo_config:
                            puntos_cont, nuevo_cont_cont, _, _, _ = procesar_tabla_segun_config(
                                table, TEMPLATES_ACTUALES, contador_global,
                                indices_forzados=ultimo_indices, config_forzada=ultimo_config
                            )
                            if puntos_cont:
                                if perfil_vert:
                                    for p in puntos_cont:
                                        if not p["temp_max"]: p["temp_max"] = perfil_vert.get("max")
                                        if not p["temp_min"]: p["temp_min"] = perfil_vert.get("min")
                                        
                                        # --- TOLERANCIA FALLBACK (Continuación) ---
                                        if (p["tolerancia"] is None or p["tolerancia"] == 0) and estado_actual["tolerancia"]:
                                            p["tolerancia"] = estado_actual["tolerancia"]
                                data["puntos"].extend(puntos_cont)
                                contador_global = nuevo_cont_cont
                data["cabecera"].update(ecuaciones_finales)

            if modo_termoreactor_detectado:
                print(f"Finalizando Modo Termoreactor: {len(buffer_puntos_termoreactor)} puntos.")
                plantilla_detectada = "TERMOREACTOR (Secuencial)"
                data["puntos"] = buffer_puntos_termoreactor

    except Exception as e:
        print(f"Error: {e}")
        traceback.print_exc()
        return data, "Error", full_text_export, "Error"

    return data, metodo_forzado, full_text_export, plantilla_detectada