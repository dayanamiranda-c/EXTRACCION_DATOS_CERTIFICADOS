import sys
import os
import importlib.util
import traceback

# --- CONFIGURACIÓN DE LA RUTA ---
# Usamos r"" para que Python interprete bien las barras invertidas de Windows
# Detectamos dinámicamente la carpeta del usuario actual
RUTA_CARPETA = os.path.join(os.path.expanduser("~"), "OneDrive - SGS", "EXTRACCION_DATOS_CERTIFICADOS")
NOMBRE_SCRIPT = "app.py"  # El nombre del archivo que contiene el código maestro

RUTA_COMPLETA = os.path.join(RUTA_CARPETA, NOMBRE_SCRIPT)

def cargar_modulo_externo():
    """Carga el script de Python desde la carpeta de OneDrive"""
    if not os.path.exists(RUTA_COMPLETA):
        print(f"ERROR: No se encuentra el archivo en: {RUTA_COMPLETA}")
        print("Verifica que la carpeta de OneDrive esté sincronizada y el archivo exista.")
        input("Presiona ENTER para salir...")
        sys.exit(1)

    try:
        # Añadimos la carpeta al path del sistema para que 'extractor.py' pueda
        # encontrar 'templates.json' u otros archivos que estén a su lado.
        if RUTA_CARPETA not in sys.path:
            sys.path.append(RUTA_CARPETA)

        # Cargar el módulo dinámicamente
        spec = importlib.util.spec_from_file_location("modulo_dinamico", RUTA_COMPLETA)
        modulo = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(modulo)
        return modulo
    except Exception as e:
        print("Error crítico al cargar el código externo:")
        print(traceback.format_exc())
        input("Presiona ENTER para salir...")
        sys.exit(1)

def main():
    print("--- SISTEMA DE EXTRACCIÓN DE CERTIFICADOS ---")
    print(f"Leyendo código fuente desde: {RUTA_CARPETA}")
    
    # 1. Cargamos el motor (extractor.py) fresco desde la carpeta
    motor = cargar_modulo_externo()
    
    # 2. Solicitamos el PDF al usuario
    ruta_pdf = input("\nArrastra el archivo PDF aquí y presiona ENTER: ").strip()
    
    # Quitar comillas si el usuario arrastró el archivo (Windows a veces las pone)
    if ruta_pdf.startswith('"') and ruta_pdf.endswith('"'):
        ruta_pdf = ruta_pdf[1:-1]

    if os.path.exists(ruta_pdf):
        print(f"\nProcesando: {os.path.basename(ruta_pdf)} ...")
        
        try:
            # --- AQUÍ EJECUTAMOS LA FUNCIÓN DE TU CÓDIGO MAESTRO ---
            # Llamamos a motor.extraer_info_pdf
            datos, metodo, texto_debug, plantilla = motor.extraer_info_pdf(ruta_pdf)
            
            print("\n" + "="*40)
            print(f"RESULTADO (Plantilla: {plantilla})")
            print("="*40)
            
            # Mostrar puntos encontrados
            if datos and "puntos" in datos:
                for p in datos["puntos"]:
                    print(f"P.Calib: {p['puntos_calibracion']} | Leído: {p['puntos_calibrados']} | Error: {p['dato_certificado']} | Inc: {p['incertidumbre']} ")
            else:
                print("No se encontraron puntos.")
                
        except Exception as e:
            print(f"\nOcurrió un error durante la ejecución: {e}")
            traceback.print_exc()
    else:
        print("\nEl archivo PDF no existe o la ruta es incorrecta.")

    print("\n" + "-"*40)
    input("Proceso finalizado. Presiona ENTER para cerrar.")

if __name__ == "__main__":
    main()