import customtkinter as ctk
from tkinter import filedialog, messagebox, Menu
import json
import os
import sys
import fitz  # PyMuPDF
from PIL import Image
import shutil  # Para copiar archivos
import importlib.util  # Para cargar el código externo

ctk.set_appearance_mode("System")
ctk.set_default_color_theme("blue")

# --- RUTAS BASE ---
if getattr(sys, 'frozen', False):
    BASE_DIR = os.path.dirname(sys.executable)
else:
    BASE_DIR = os.path.dirname(os.path.abspath(__file__))

LOCAL_SETTINGS = os.path.join(BASE_DIR, "app_settings.json") 

class PDFViewerFrame(ctk.CTkFrame):
    def __init__(self, master, **kwargs):
        super().__init__(master, **kwargs)
        self.doc = None
        self.current_page = 0
        self.zoom_level = 1.0
        
        self.controls = ctk.CTkFrame(self, height=40, fg_color="transparent")
        self.controls.pack(fill="x", padx=5, pady=5)
        
        self.btn_prev = ctk.CTkButton(self.controls, text="<", width=30, command=self.prev_page, state="disabled")
        self.btn_prev.pack(side="left", padx=2)
        self.lbl_page = ctk.CTkLabel(self.controls, text="Pag: 0/0", width=60)
        self.lbl_page.pack(side="left", padx=5)
        self.btn_next = ctk.CTkButton(self.controls, text=">", width=30, command=self.next_page, state="disabled")
        self.btn_next.pack(side="left", padx=2)
        
        self.btn_zoom_out = ctk.CTkButton(self.controls, text="-", width=30, command=self.zoom_out)
        self.btn_zoom_out.pack(side="right", padx=2)
        self.lbl_zoom = ctk.CTkLabel(self.controls, text="100%", width=50)
        self.lbl_zoom.pack(side="right", padx=5)
        self.btn_zoom_in = ctk.CTkButton(self.controls, text="+", width=30, command=self.zoom_in)
        self.btn_zoom_in.pack(side="right", padx=2)

        self.scroll_area = ctk.CTkScrollableFrame(self, label_text="Visor PDF")
        self.scroll_area.pack(fill="both", expand=True, padx=5, pady=5)
        self.lbl_image = ctk.CTkLabel(self.scroll_area, text="Sin archivo cargado")
        self.lbl_image.pack(expand=True, fill="both")

    def load_pdf(self, path):
        try:
            self.doc = fitz.open(path)
            self.current_page = 0
            self.update_controls()
            self.show_page()
        except Exception as e:
            self.lbl_image.configure(text=f"Error: {e}", image=None)

    def update_controls(self):
        if not self.doc: return
        total = len(self.doc)
        self.lbl_page.configure(text=f"Pag: {self.current_page + 1}/{total}")
        self.btn_prev.configure(state="normal" if self.current_page > 0 else "disabled")
        self.btn_next.configure(state="normal" if self.current_page < total - 1 else "disabled")
        self.lbl_zoom.configure(text=f"{int(self.zoom_level * 100)}%")

    def show_page(self):
        if not self.doc: return
        page = self.doc.load_page(self.current_page)
        mat = fitz.Matrix(self.zoom_level, self.zoom_level)
        pix = page.get_pixmap(matrix=mat)
        img = Image.frombytes("RGB", [pix.width, pix.height], pix.samples)
        ctk_img = ctk.CTkImage(light_image=img, dark_image=img, size=(pix.width, pix.height))
        self.lbl_image.configure(image=ctk_img, text="")
        self.lbl_image.image = ctk_img

    def next_page(self):
        if self.doc and self.current_page < len(self.doc) - 1:
            self.current_page += 1
            self.update_controls()
            self.show_page()

    def prev_page(self):
        if self.doc and self.current_page > 0:
            self.current_page -= 1
            self.update_controls()
            self.show_page()

    def zoom_in(self):
        if self.zoom_level < 3.0:
            self.zoom_level += 0.2
            self.update_controls()
            self.show_page()

    def zoom_out(self):
        if self.zoom_level > 0.4:
            self.zoom_level -= 0.2
            self.update_controls()
            self.show_page()

class App(ctk.CTk):
    def __init__(self):
        super().__init__()
        self.title("Gestor de Certificados")
        
        # Configuración de pantalla adaptable
        screen_width = self.winfo_screenwidth()
        screen_height = self.winfo_screenheight()
        w = int(screen_width * 0.90)
        h = int(screen_height * 0.90)
        x = int((screen_width - w) / 2)
        y = int((screen_height - h) / 2)
        self.geometry(f"{w}x{h}+{x}+{y}")
        self.minsize(1200, 700) # Un poco más ancho mínimo por las nuevas columnas
        
        # --- VARIABLES DE RUTA ---
        self.ruta_codigo = "" 
        self.ruta_json = ""    
        self.ruta_pdf = ""     
        
        self.archivo_seleccionado = None
        self.entries_cabecera = {}
        self.rows_resultados = [] 
        
        # Configuración de Columnas (9 columnas ahora)
        self.col_widths = [70, 70, 50, 50, 50, 70, 60, 60, 60, 70]
        self.col_keys = ["pc", "pl", "uni", "sen", "tol", "inc", "uni_t", "max", "min", "err"]
        self.btn_del_width = 30 

        # Cargar ajustes
        self.cargar_ajustes_locales()
        if not self.ruta_codigo or not self.ruta_json:
            self.detectar_rutas_automaticas()

        # ==========================================================
        # NUEVA ESTRUCTURA: PESTAÑAS SUPERIORES (Ganar espacio)
        # ==========================================================
        self.grid_columnconfigure(0, weight=1)
        self.grid_rowconfigure(0, weight=1)

        self.main_tabs = ctk.CTkTabview(self)
        self.main_tabs.grid(row=0, column=0, sticky="nsew", padx=10, pady=5)
        
        # Crear las dos pestañas principales
        self.tab_inicio = self.main_tabs.add("  📂  INICIO  ")
        self.tab_config = self.main_tabs.add("  ⚙️  CONFIGURACIÓN  ")

        # Asignamos los frames a las pestañas para reutilizar tu código existente
        self.frame_home = self.tab_inicio
        self.frame_settings = self.tab_config
        
        # Configurar expansión interna de las pestañas
        self.frame_home.grid_columnconfigure(0, weight=1)
        self.frame_home.grid_rowconfigure(0, weight=1) # Importante para que el contenido baje
        self.frame_settings.grid_columnconfigure(0, weight=1)

        # Construir UI
        self.setup_home_ui()
        self.setup_settings_ui()
        
        self.after(500, self.validar_rutas_criticas)

    # =================================================================
    # DETECCIÓN AUTOMÁTICA DE RUTAS (SGS)
    # =================================================================
    def detectar_rutas_automaticas(self):
        """
        Busca la carpeta de OneDrive y fuerza el uso de slashes normales (/)
        """
        try:
            user_home = os.path.expanduser("~")
            posibles_onedrive = [
                os.path.join(user_home, "OneDrive - SGS"),
                os.path.join(user_home, "OneDrive")
            ]
            
            ruta_base = None
            for p in posibles_onedrive:
                if os.path.exists(p):
                    ruta_base = p
                    break
            
            if ruta_base:
                # Definir subcarpetas y FORZAR slash normal
                path_cod = os.path.join(ruta_base, "EXTRACCION_DATOS_CERTIFICADOS").replace("\\", "/")
                path_jsn = os.path.join(ruta_base, "EQUIPOS - Carga_Certificados").replace("\\", "/")
                path_pdf = os.path.join(ruta_base, "EQUIPOS - EQUIPOS_CERTIFICADOS").replace("\\", "/")
                
                cambios = False
                if os.path.exists(path_cod): 
                    self.ruta_codigo = path_cod; cambios = True
                if os.path.exists(path_jsn): 
                    self.ruta_json = path_jsn; cambios = True
                if os.path.exists(path_pdf): 
                    self.ruta_pdf = path_pdf; cambios = True
                
                if cambios:
                    print("Rutas detectadas automáticamente (Normalizadas).")
                    self.guardar_ajustes_locales()
        except Exception as e:
            print(f"Error en autodetección: {e}")

    # =================================================================
    # MOTOR DINÁMICO
    # =================================================================
    def cargar_extractor_externo(self):
        if not self.ruta_codigo:
            messagebox.showerror("Error", "No se ha configurado la ruta del Código/Plantillas.")
            return None
        ruta_script = os.path.join(self.ruta_codigo, "extractor.py")
        if not os.path.exists(ruta_script):
            messagebox.showerror("Error Crítico", f"No se encuentra 'extractor.py' en:\n{self.ruta_codigo}")
            return None
        try:
            if self.ruta_codigo not in sys.path: sys.path.append(self.ruta_codigo)
            spec = importlib.util.spec_from_file_location("extractor_dinamico", ruta_script)
            modulo = importlib.util.module_from_spec(spec)
            spec.loader.exec_module(modulo)
            if hasattr(modulo, "configurar_ruta_compartida"):
                modulo.configurar_ruta_compartida(self.ruta_codigo)
            return modulo
        except Exception as e:
            messagebox.showerror("Error de Carga", f"Fallo al cargar el código externo:\n{e}")
            return None

    # =================================================================
    # INTERFAZ Y HELPERS
    # =================================================================
    def mover_foco(self, row_idx, col_idx, delta_row, delta_col):
        new_r = row_idx + delta_row
        new_c = col_idx + delta_col
        if 0 <= new_r < len(self.rows_resultados) and 0 <= new_c < len(self.col_keys):
            key = self.col_keys[new_c]
            entry = self.rows_resultados[new_r]["entries"][key]
            entry.focus_set()
            entry.select_range(0, 'end')

    def rellenar_columna_shortcut(self, event, row_idx, col_idx):
        col_key = self.col_keys[col_idx]
        self.rellenar_columna(row_idx, col_key)
        return "break"

    def mostrar_menu_contextual(self, event, row_idx, col_key):
        menu = Menu(self, tearoff=0)
        menu.add_command(label="⬇ Rellenar hacia abajo (Ctrl+D)", command=lambda: self.rellenar_columna(row_idx, col_key))
        menu.tk_popup(event.x_root, event.y_root)

    def rellenar_columna(self, start_idx, col_key):
        if start_idx >= len(self.rows_resultados): return
        valor = self.rows_resultados[start_idx]["entries"][col_key].get()
        for i in range(start_idx + 1, len(self.rows_resultados)):
            entry = self.rows_resultados[i]["entries"][col_key]
            entry.delete(0, "end")
            entry.insert(0, valor)

    def pegar_desde_excel(self, event, start_row, start_col_idx):
        try: clipboard = self.clipboard_get()
        except: return 
        rows_data = clipboard.split('\n')
        rows_data = [r for r in rows_data if r.strip() != ""]
        for r, row_str in enumerate(rows_data):
            cols_data = row_str.split('\t')
            target_row = start_row + r
            while target_row >= len(self.rows_resultados):
                self.agregar_fila_resultado({})
            for c, val in enumerate(cols_data):
                target_col_idx = start_col_idx + c
                if target_col_idx < len(self.col_keys):
                    key = self.col_keys[target_col_idx]
                    entry = self.rows_resultados[target_row]["entries"][key]
                    val_clean = val.strip().replace('\r', '')
                    entry.delete(0, "end")
                    entry.insert(0, val_clean)
        return "break"

    def cargar_ajustes_locales(self):
        if os.path.exists(LOCAL_SETTINGS):
            try:
                with open(LOCAL_SETTINGS, "r", encoding="utf-8") as f:
                    data = json.load(f)
                    self.ruta_codigo = data.get("ruta_codigo", "")
                    self.ruta_json = data.get("ruta_json", "")
                    self.ruta_pdf = data.get("ruta_pdf", "")
            except: pass

    def guardar_ajustes_locales(self):
        try:
            data = {
                "ruta_codigo": self.ruta_codigo,
                "ruta_json": self.ruta_json,
                "ruta_pdf": self.ruta_pdf
            }
            with open(LOCAL_SETTINGS, "w", encoding="utf-8") as f: 
                json.dump(data, f)
            # messagebox.showinfo("Guardado", f"Configuración guardada correctamente.") # Opcional
        except Exception as e:
            messagebox.showerror("Error", f"No se pudo guardar: {e}")

    def validar_rutas_criticas(self):
        if not self.ruta_codigo or not os.path.exists(self.ruta_codigo):
            messagebox.showwarning("Configuración", "No se detectaron las rutas automáticamente.\nPor favor configura las carpetas manualmente.")
            # Si usaste el código de pestañas nuevo, asegúrate de que esto cambie a la pestaña config
            self.main_tabs.set("  ⚙️  CONFIGURACIÓN  ") 
        else:
            self.cargar_combo_plantillas()
            self.refresh_templates_list()  # <--- ¡AGREGA ESTA LÍNEA!

    def setup_home_ui(self):
        # Top Bar dentro de la pestaña Inicio
        self.top_bar = ctk.CTkFrame(self.frame_home, fg_color="#EBEBEB", corner_radius=6)
        self.top_bar.pack(fill="x", padx=5, pady=5)
        
        ctk.CTkButton(self.top_bar, text="📂 Cargar PDF", command=self.seleccionar_archivo, width=120).pack(side="left", padx=10)
        self.lbl_file_name = ctk.CTkLabel(self.top_bar, text="Ningún archivo seleccionado", text_color="gray", font=("Arial", 12))
        self.lbl_file_name.pack(side="left", padx=5)
        
        self.btn_procesar = ctk.CTkButton(self.top_bar, text="▶ PROCESAR", command=self.procesar_pdf, fg_color="#2CC985", text_color="white", width=120, font=("Arial", 12, "bold"))
        self.btn_procesar.pack(side="right", padx=10)
        
        self.combo_plantillas = ctk.CTkComboBox(self.top_bar, values=["Automático"], width=200)
        self.combo_plantillas.pack(side="right", padx=5)
        ctk.CTkLabel(self.top_bar, text="Plantilla:", font=("Arial", 11, "bold")).pack(side="right", padx=5)

        # Split Frame (Izquierda: Visor, Derecha: Datos)
        self.split_frame = ctk.CTkFrame(self.frame_home, fg_color="transparent")
        self.split_frame.pack(fill="both", expand=True, padx=0, pady=5)
        
        # Configuramos pesos para que se adapte
        self.split_frame.grid_columnconfigure(0, weight=4) # Visor (40%)
        self.split_frame.grid_columnconfigure(1, weight=6) # Datos (60% - necesita más espacio ahora)
        self.split_frame.grid_rowconfigure(0, weight=1)

        # --- IZQUIERDA: VISOR ---
        self.left_tabs = ctk.CTkTabview(self.split_frame)
        self.left_tabs.grid(row=0, column=0, sticky="nsew", padx=(0, 5))
        self.left_tabs.add("Visor")
        self.left_tabs.add("Texto Raw")
        
        self.pdf_viewer = PDFViewerFrame(self.left_tabs.tab("Visor"))
        self.pdf_viewer.pack(fill="both", expand=True)
        
        self.txt_debug = ctk.CTkTextbox(self.left_tabs.tab("Texto Raw"), font=("Consolas", 11))
        self.txt_debug.pack(fill="both", expand=True)

        # --- DERECHA: FORMULARIO ---
        self.right_frame = ctk.CTkFrame(self.split_frame)
        self.right_frame.grid(row=0, column=1, sticky="nsew", padx=(5, 0))
        
        self.scroll_form = ctk.CTkScrollableFrame(self.right_frame, label_text="Datos Extraídos")
        self.scroll_form.pack(fill="both", expand=True, padx=5, pady=5)

        # Cabecera
        self.frame_cabecera = ctk.CTkFrame(self.scroll_form, fg_color="transparent")
        self.frame_cabecera.pack(fill="x", pady=5)
        ctk.CTkLabel(self.frame_cabecera, text="CABECERA", font=("Arial", 12, "bold"), text_color="#3B8ED0").pack(anchor="w")
        
        # Resultados
        ctk.CTkLabel(self.scroll_form, text="RESULTADOS", font=("Arial", 12, "bold"), text_color="#3B8ED0").pack(anchor="w", pady=(15, 0))
        
        # Headers de Tabla
        self.header_frame = ctk.CTkFrame(self.scroll_form, fg_color="#DDDDDD", height=35)
        self.header_frame.pack(fill="x", pady=(5,0))
        
        col_names = ["P. Calib", "P. Leído", "Unidad", "Sensor", "Tol", "Incert.", "Unidad T.", "T. Max", "T. Min", "Dato Cert"] # Headers actualizados
        
        for i, col in enumerate(col_names):
            # Usamos un frame wrapper para centrar mejor
            f_h = ctk.CTkFrame(self.header_frame, width=self.col_widths[i], height=30, fg_color="transparent")
            f_h.pack(side="left", padx=1, fill="y")
            f_h.pack_propagate(False)
            lbl = ctk.CTkLabel(f_h, text=col, font=("Arial", 10, "bold"))
            lbl.place(relx=0.5, rely=0.5, anchor="center")
            
        f_end = ctk.CTkFrame(self.header_frame, width=self.btn_del_width, height=30, fg_color="transparent")
        f_end.pack(side="left", padx=2)

        # Filas
        self.rows_frame = ctk.CTkFrame(self.scroll_form, fg_color="transparent")
        self.rows_frame.pack(fill="x", pady=2)
        
        # Botones inferiores
        f_btns = ctk.CTkFrame(self.scroll_form, fg_color="transparent")
        f_btns.pack(fill="x", pady=5)
        ctk.CTkButton(f_btns, text="+ Agregar Fila", command=lambda: self.agregar_fila_resultado({}), height=28, fg_color="#555").pack(side="left")
        
        self.btn_export = ctk.CTkButton(self.right_frame, text="💾 GUARDAR DATOS", command=self.exportar_json, height=45, font=("Arial", 14, "bold"), fg_color="green")
        self.btn_export.pack(fill="x", padx=10, pady=10)
    
    def setup_settings_ui(self):
        # Este frame ahora es la pestaña, así que usamos pack directo
        self.tab_settings = ctk.CTkTabview(self.frame_settings)
        self.tab_settings.pack(fill="both", expand=True, padx=10, pady=10)
        
        self.tab_settings.add("Rutas")
        self.tab_settings.add("Plantillas")
        
        f_rutas = ctk.CTkScrollableFrame(self.tab_settings.tab("Rutas"))
        f_rutas.pack(fill="both", expand=True, padx=20, pady=20)
        
        # BOTÓN MAGICO
        ctk.CTkButton(f_rutas, text="✨ Detectar Rutas Automáticamente", command=self.ui_detectar_rutas, height=35, fg_color="#333").pack(fill="x", pady=(0, 20))

        # 1. Ruta Código 
        ctk.CTkLabel(f_rutas, text="1. Carpeta Código y Plantillas (Origen):", font=("Arial", 12, "bold")).pack(anchor="w", pady=(10,0))
        self.entry_cod = ctk.CTkEntry(f_rutas)
        self.entry_cod.insert(0, self.ruta_codigo)
        self.entry_cod.pack(fill="x", pady=5)
        ctk.CTkButton(f_rutas, text="Buscar...", command=lambda: self.buscar_carpeta_generica("cod"), height=25).pack(anchor="e")

        # 2. Ruta JSON 
        ctk.CTkLabel(f_rutas, text="2. Carpeta Destino DATOS (JSON):", font=("Arial", 12, "bold")).pack(anchor="w", pady=(10,0))
        self.entry_json = ctk.CTkEntry(f_rutas)
        self.entry_json.insert(0, self.ruta_json)
        self.entry_json.pack(fill="x", pady=5)
        ctk.CTkButton(f_rutas, text="Buscar...", command=lambda: self.buscar_carpeta_generica("json"), height=25).pack(anchor="e")

        # 3. Ruta PDF 
        ctk.CTkLabel(f_rutas, text="3. Carpeta Destino DOCUMENTOS (PDF):", font=("Arial", 12, "bold")).pack(anchor="w", pady=(10,0))
        self.entry_pdf = ctk.CTkEntry(f_rutas)
        self.entry_pdf.insert(0, self.ruta_pdf)
        self.entry_pdf.pack(fill="x", pady=5)
        ctk.CTkButton(f_rutas, text="Buscar...", command=lambda: self.buscar_carpeta_generica("pdf"), height=25).pack(anchor="e")

        ctk.CTkButton(f_rutas, text="GUARDAR CONFIGURACIÓN", command=self.guardar_todo_ui, height=40, fg_color="green").pack(side="bottom", pady=20)

        self.setup_template_creator(self.tab_settings.tab("Plantillas"))

    def ui_detectar_rutas(self):
        self.detectar_rutas_automaticas()
        self.entry_cod.delete(0, "end"); self.entry_cod.insert(0, self.ruta_codigo)
        self.entry_json.delete(0, "end"); self.entry_json.insert(0, self.ruta_json)
        self.entry_pdf.delete(0, "end"); self.entry_pdf.insert(0, self.ruta_pdf)
        messagebox.showinfo("Auto-Detect", "Rutas detectadas y actualizadas.")

    def setup_template_creator(self, parent):
        self.f_list_templates = ctk.CTkScrollableFrame(parent, label_text="Plantillas en OneDrive", height=150)
        self.f_list_templates.pack(fill="x", padx=10, pady=5)
        self.f_editor = ctk.CTkScrollableFrame(parent)
        self.f_editor.pack(fill="both", expand=True, padx=10, pady=5)
        
        f_head_edit = ctk.CTkFrame(self.f_editor, fg_color="transparent")
        f_head_edit.pack(fill="x", pady=5, padx=5)
        ctk.CTkLabel(f_head_edit, text="Editor de Plantilla", font=("Arial", 14, "bold")).pack(side="left")
        ctk.CTkButton(f_head_edit, text="📄 NUEVA", width=80, height=25, command=self.limpiar_formulario_plantilla, fg_color="#555").pack(side="right")
        
        f_nom = ctk.CTkFrame(self.f_editor, fg_color="transparent")
        f_nom.pack(fill="x", padx=5)
        ctk.CTkLabel(f_nom, text="Nombre:").pack(side="left")
        self.entry_tpl_name = ctk.CTkEntry(f_nom)
        self.entry_tpl_name.pack(side="left", fill="x", expand=True, padx=5)
        self.chk_consecutivo = ctk.CTkCheckBox(self.f_editor, text="Usar Numeración 1, 2, 3...")
        self.chk_consecutivo.pack(anchor="w", padx=5, pady=5)
        
        f_grid = ctk.CTkFrame(self.f_editor)
        f_grid.pack(fill="both", expand=True, padx=5, pady=5)
        self.entries_tpl = {}
        campos = [("COL. REFERENCIA", "referencia"), ("COL. LECTURA", "lectura"), ("COL. ERROR", "error"), ("COL. TOLERANCIA", "tolerancia"), ("COL. INCERTIDUMBRE", "incertidumbre"), ("COL. MÁXIMO", "max"), ("COL. MÍNIMO", "min")]
        for i, (label, key) in enumerate(campos):
            ctk.CTkLabel(f_grid, text=label + ":", anchor="w").grid(row=i, column=0, padx=5, pady=2, sticky="w")
            ent = ctk.CTkEntry(f_grid, placeholder_text="Palabras clave...")
            ent.grid(row=i, column=1, padx=5, pady=2, sticky="ew")
            self.entries_tpl[key] = ent
        f_grid.grid_columnconfigure(1, weight=1)
        ctk.CTkButton(self.f_editor, text="💾 GUARDAR PLANTILLA", command=self.guardar_plantilla, fg_color="#2CC985").pack(pady=10)

    def limpiar_formulario_plantilla(self):
        self.entry_tpl_name.delete(0, "end")
        self.chk_consecutivo.deselect()
        for entry in self.entries_tpl.values(): entry.delete(0, "end")

    def refresh_templates_list(self):
        for w in self.f_list_templates.winfo_children(): w.destroy()
        self.f_list_templates.grid_columnconfigure(0, weight=1)
        self.f_list_templates.grid_columnconfigure(1, weight=1)
        self.f_list_templates.grid_columnconfigure(2, weight=1)

        if not self.ruta_codigo: return
        motor = self.cargar_extractor_externo()
        if motor:
            templates = motor.cargar_templates()
            for i, tpl in enumerate(templates):
                r = i // 3
                c = i % 3
                btn = ctk.CTkButton(self.f_list_templates, text=f"📄 {tpl['nombre']}", command=lambda t=tpl: self.cargar_plantilla_editor(t), fg_color="transparent", border_width=1, border_color="gray", text_color=("gray10", "gray90"), height=40)
                btn.grid(row=r, column=c, padx=5, pady=5, sticky="nsew")

    def cargar_combo_plantillas(self):
        motor = self.cargar_extractor_externo()
        if not motor: return
        items = ["Automático"]
        for t in motor.cargar_templates(): items.append(t["nombre"])
        self.combo_plantillas.configure(values=items)
        self.combo_plantillas.set("Automático")

    def cargar_plantilla_editor(self, tpl_data):
        self.limpiar_formulario_plantilla()
        self.entry_tpl_name.insert(0, tpl_data["nombre"])
        if tpl_data.get("usar_consecutivo"): self.chk_consecutivo.select()
        cols = tpl_data.get("columnas", {})
        for key, entry in self.entries_tpl.items():
            entry.insert(0, ", ".join(cols.get(key, [])))

    def guardar_plantilla(self):
        if not self.ruta_codigo: return messagebox.showerror("Error", "Configura la ruta de código primero.")
        nombre = self.entry_tpl_name.get().strip()
        if not nombre: return
        
        nueva = {"nombre": nombre, "usar_consecutivo": bool(self.chk_consecutivo.get()), "columnas": {}, "obligatorias": []}
        for key, entry in self.entries_tpl.items():
            txt = entry.get()
            lista = [x.strip() for x in txt.split(",") if x.strip()]
            nueva["columnas"][key] = lista
            if key in ["referencia", "error"] and lista: nueva["obligatorias"].append(key)
            
        file_path = os.path.join(self.ruta_codigo, "templates.json")
        data = []
        if os.path.exists(file_path):
            try:
                with open(file_path, "r", encoding="utf-8") as f: data = json.load(f)
            except: pass
            
        idx = -1
        for i, d in enumerate(data):
            if d["nombre"] == nombre: idx = i; break
        if idx != -1: data[idx] = nueva
        else: data.append(nueva)
        
        try:
            with open(file_path, "w", encoding="utf-8") as f: json.dump(data, f, indent=4)
            messagebox.showinfo("Éxito", "Plantilla guardada.")
            self.refresh_templates_list()
            self.cargar_combo_plantillas()
        except Exception as e: messagebox.showerror("Error", str(e))

    def guardar_todo_ui(self):
        self.ruta_codigo = self.entry_cod.get()
        self.ruta_json = self.entry_json.get()
        self.ruta_pdf = self.entry_pdf.get()
        self.guardar_ajustes_locales()
        self.refresh_templates_list()
        self.cargar_combo_plantillas()

    def buscar_carpeta_generica(self, tipo):
        p = filedialog.askdirectory()
        if p:
            p = p.replace("\\", "/")
            
            if tipo == "cod":
                self.entry_cod.delete(0, "end"); self.entry_cod.insert(0, p)
            elif tipo == "json":
                self.entry_json.delete(0, "end"); self.entry_json.insert(0, p)
            elif tipo == "pdf":
                self.entry_pdf.delete(0, "end"); self.entry_pdf.insert(0, p)

    def seleccionar_archivo(self):
        path = filedialog.askopenfilename(filetypes=[("PDF Files", "*.pdf")])
        if path:
            self.archivo_seleccionado = path
            self.lbl_file_name.configure(text=os.path.basename(path), text_color="black")
            self.pdf_viewer.load_pdf(path)

    def procesar_pdf(self):
        if not self.archivo_seleccionado: return
        motor = self.cargar_extractor_externo()
        if not motor: return 

        try:
            sel = self.combo_plantillas.get()
            filtro = sel if sel != "Automático" else None
            
            datos, metodo_usado, texto_raw, nombre_plantilla = motor.extraer_info_pdf(
                self.archivo_seleccionado, {}, "Auto", filtro_plantilla=filtro
            )

            self.renderizar_cabecera(datos.get("cabecera", {}))
            self.renderizar_tabla(datos.get("puntos", []))
            self.txt_debug.delete("0.0", "end")
            self.txt_debug.insert("0.0", texto_raw)
            
            msg = f"Lectura exitosa.\nPlantilla: {nombre_plantilla}"
            if filtro: msg += " (FORZADA)"
            messagebox.showinfo("Proceso Terminado", msg)
            
        except Exception as e:
            messagebox.showerror("Error", f"Error crítico: {e}")

    def renderizar_cabecera(self, data_cabecera):
        for w in self.frame_cabecera.winfo_children(): 
            if isinstance(w, ctk.CTkFrame): w.destroy()
        self.entries_cabecera = {}
        campos = ["nombre_equipo", "codigo_equipo", "marca", "numero_serie", "modelo", "certificado_calibracion", "fecha_calibracion", "ecuacion_error", "ecuacion_lectura", "ecuacion_incertidumbre"]
        for key in campos:
            f = ctk.CTkFrame(self.frame_cabecera, fg_color="transparent", height=28)
            f.pack(fill="x", pady=1)
            lbl = ctk.CTkLabel(f, text=key.replace("_", " ").upper(), width=120, anchor="w", font=("Arial", 10))
            lbl.pack(side="left")
            entry = ctk.CTkEntry(f, height=25)
            entry.insert(0, str(data_cabecera.get(key, "") or ""))
            entry.pack(side="right", fill="x", expand=True)
            self.entries_cabecera[key] = entry

    def renderizar_tabla(self, data_puntos):
        for w in self.rows_frame.winfo_children(): w.destroy()
        self.rows_resultados = []
        if not data_puntos: self.agregar_fila_resultado({})
        else:
            for p in data_puntos: self.agregar_fila_resultado(p)

    def agregar_fila_resultado(self, valores):
        row_widget = ctk.CTkFrame(self.rows_frame, fg_color="transparent")
        row_widget.pack(fill="x", pady=1)
        current_row_idx = len(self.rows_resultados)

        def create_entry(val, col_idx):
            e = ctk.CTkEntry(row_widget, width=self.col_widths[col_idx])
            e.insert(0, str(val))
            e.pack(side="left", padx=2)
            col_key = self.col_keys[col_idx]
            e.bind("<Control-v>", lambda event: self.pegar_desde_excel(event, current_row_idx, col_idx))
            e.bind("<Control-d>", lambda event: self.rellenar_columna_shortcut(event, current_row_idx, col_idx))
            e.bind("<Button-3>", lambda event: self.mostrar_menu_contextual(event, current_row_idx, col_key))
            e.bind("<Up>", lambda event: self.mover_foco(current_row_idx, col_idx, -1, 0))
            e.bind("<Down>", lambda event: self.mover_foco(current_row_idx, col_idx, 1, 0))
            return e

        e_pc = create_entry(valores.get("puntos_calibracion", ""), 0)
        e_pl = create_entry(valores.get("puntos_calibrados", ""), 1)
        e_uni = create_entry(valores.get("unidad", ""), 2)
        e_sen = create_entry(valores.get("sensor", ""), 3)
        e_tol = create_entry(valores.get("tolerancia", 0.0), 4)
        e_inc = create_entry(valores.get("incertidumbre", 0.0), 5)
        e_ut = create_entry(valores.get("unidad_t", ""), 6)
        e_max = create_entry(valores.get("temp_max") or "", 7)
        e_min = create_entry(valores.get("temp_min") or "", 8)
        e_err = create_entry(valores.get("dato_certificado", "") or "", 9)

        btn_del = ctk.CTkButton(row_widget, text="x", width=self.btn_del_width, fg_color="#CC0000", command=lambda: row_widget.destroy())
        btn_del.pack(side="left", padx=2)
        
        self.rows_resultados.append({
                    "widget": row_widget, 
                    "entries": {
                        "pc": e_pc, "pl": e_pl, 
                        "uni": e_uni, "sen": e_sen, # Agregados
                        "tol": e_tol, "inc": e_inc, "uni_t": e_ut, "max": e_max, "min": e_min, "err": e_err
                    }
                })
    # =================================================================
    # EXPORTACIÓN ESTRATÉGICA
    # =================================================================
    def exportar_json(self):
        if not self.archivo_seleccionado:
            messagebox.showerror("Error", "No hay archivo PDF cargado.")
            return

        # 1. Preparar Cabecera
        final = {"cabecera": {}, "puntos": []}
        for k, v in self.entries_cabecera.items(): 
            val = v.get().strip()
            final["cabecera"][k] = val if val else None

        # NOMBRE ORIGINAL DEL PDF (Puntero para Automate)
        nombre_pdf_original = os.path.basename(self.archivo_seleccionado)
        final["referencia_pdf"] = {
            "nombre_original": nombre_pdf_original
        }

        # Funciones auxiliares fuera del bucle para optimizar
        def to_float(x):
            if not x: return None
            try: return float(x.replace(",", "."))
            except: return None
            
        def to_int(x):
            if not x: return None
            try: return int(float(x.replace(",", "."))) 
            except: return None

        # 2. Preparar Tabla (con conversión numérica)
        for row in self.rows_resultados:
            # CRÍTICO: Verificar si el widget aún existe (no fue borrado con la 'x')
            if not row["widget"].winfo_exists():
                continue

            try:
                raw_pc = row["entries"]["pc"].get().strip()
                raw_pl = row["entries"]["pl"].get().strip()
                raw_uni = row["entries"]["uni"].get().strip()
                raw_sen = row["entries"]["sen"].get().strip()
                raw_tol = row["entries"]["tol"].get().strip()
                raw_inc = row["entries"]["inc"].get().strip()
                raw_uni_t = row["entries"]["uni_t"].get().strip()
                raw_max = row["entries"]["max"].get().strip()
                raw_min = row["entries"]["min"].get().strip()
                raw_err = row["entries"]["err"].get().strip()

                d = {
                    "puntos_calibracion": to_int(raw_pc),
                    "puntos_calibrados": to_float(raw_pl),
                    "unidad": raw_uni,  # Texto directo, no convertir a float
                    "sensor": raw_sen,  # Texto directo
                    "tolerancia": to_float(raw_tol),
                    "incertidumbre": to_float(raw_inc),
                    "unidad_t": raw_uni_t,
                    "temp_max": to_float(raw_max),
                    "temp_min": to_float(raw_min),
                    "dato_certificado": to_float(raw_err)
                }
                if any(v is not None for v in d.values()): final["puntos"].append(d)
            except: pass

        # 3. Nombre del JSON
        cod = final["cabecera"].get("codigo_equipo", "S-COD") or "S-COD"
        cert = final["cabecera"].get("certificado_calibracion", "S-CERT") or "S-CERT"
        safe_name_json = f"{cod}_{cert}".replace("/", "-").replace("\\", "-").replace(":", "")
        safe_name_json = "".join([c for c in safe_name_json if c.isalnum() or c in "-_."]) + ".json"

        msg_info = ""
        ok_cloud = False
        
        # 4. SUBIR PDF A CARPETA PDF (Nombre Original)
        if self.ruta_pdf and os.path.exists(self.ruta_pdf):
            try:
                destino_pdf = os.path.join(self.ruta_pdf, nombre_pdf_original)
                shutil.copy2(self.archivo_seleccionado, destino_pdf)
                msg_info += f"✔ PDF subido: {nombre_pdf_original}\n"
            except Exception as e:
                msg_info += f"❌ Error PDF: {e}\n"
        
        # 5. SUBIR JSON A CARPETA JSON (Trigger)
        if self.ruta_json and os.path.exists(self.ruta_json):
            try:
                destino_json = os.path.join(self.ruta_json, safe_name_json)
                with open(destino_json, "w", encoding="utf-8") as f: 
                    json.dump(final, f, indent=4, ensure_ascii=False)
                msg_info += f"✔ JSON subido: {safe_name_json}\n"
                ok_cloud = True
            except Exception as e:
                msg_info += f"❌ Error JSON: {e}\n"

        if ok_cloud:
            messagebox.showinfo("Éxito", msg_info)
        else:
            messagebox.showwarning("Atención", f"Hubo problemas en la subida:\n{msg_info}")

if __name__ == "__main__":
    app = App()
    app.mainloop()