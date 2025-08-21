import os
import streamlit as st
import pandas as pd
from crewai import Agent, Task, Crew, Process, Tool
from dotenv import load_dotenv

# --- CONFIGURACIÓN INICIAL ---
load_dotenv()

# --- 1. LA HERRAMIENTA "REAL": CONEXIÓN A LA BASE DE DATOS (GOOGLE SHEETS) ---

# ID de tu hoja de cálculo de Google Sheets
# REEMPLAZA ESTO con el ID de tu propia hoja.
GOOGLE_SHEET_ID = '13aIak7LGg6jwePXwPA39MdNyhmQOrqnb3vxS1t5VYaM'

# Función para cargar los datos de una pestaña específica
def cargar_datos_reales(tipo_dato: str) -> pd.DataFrame:
    """Carga datos desde una pestaña específica de la hoja de Google pública."""
    if tipo_dato not in ['Materiales', 'ManoDeObra', 'Equipos']:
        return pd.DataFrame()
    url = f'https://docs.google.com/spreadsheets/d/{GOOGLE_SHEET_ID}/gviz/tq?tqx=out:csv&sheet={tipo_dato}'
    try:
        df = pd.read_csv(url)
        return df
    except Exception as e:
        st.error(f"Error al cargar datos de {tipo_dato}: {e}")
        return pd.DataFrame()

# Creamos una "Tool" (Herramienta) que los agentes podrán usar.
class BuscadorPreciosTool(Tool):
    name: str = "Buscador de Precios en Base de Datos Real"
    description: str = "Útil para buscar el precio unitario de materiales, mano de obra o equipos. La entrada debe ser el nombre exacto del ítem a buscar (ej: 'Cemento Gris Argos 50kg')."

    def _run(self, termino_busqueda: str) -> str:
        # Busca en las 3 bases de datos
        df_materiales = cargar_datos_reales('Materiales')
        df_mano_obra = cargar_datos_reales('ManoDeObra')
        df_equipos = cargar_datos_reales('Equipos')

        # Buscar en materiales
        resultado = df_materiales[df_materiales['descripcion'].str.contains(termino_busqueda, case=False)]
        if not resultado.empty:
            return f"Encontrado en Materiales: {resultado.to_dict('records')[0]}"

        # Buscar en mano de obra
        resultado = df_mano_obra[df_mano_obra['descripcion'].str.contains(termino_busqueda, case=False)]
        if not resultado.empty:
            return f"Encontrado en Mano de Obra: {resultado.to_dict('records')[0]}"

        # Buscar en equipos
        resultado = df_equipos[df_equipos['descripcion'].str.contains(termino_busqueda, case=False)]
        if not resultado.empty:
            return f"Encontrado en Equipos: {resultado.to_dict('records')[0]}"
            
        return f"No se encontró ningún ítem con el nombre '{termino_busqueda}'."

# Instanciamos la herramienta
buscador_precios_tool = BuscadorPreciosTool()


# --- 2. EL BACKEND: DEFINICIÓN DE AGENTES Y TAREAS ---
# (Usamos los mismos agentes, pero ahora el de APU es más poderoso)

agente_tecnico = Agent(
    role='Ingeniero Civil de Cantidades de Obra',
    goal='Desglosar la descripción de un proyecto en una lista detallada de ítems constructivos medibles.',
    backstory='Eres un Ingeniero Civil experto en crear listas de ítems para presupuestos, detallando exactamente qué se va a construir.',
    verbose=True, allow_delegation=False, llm='gemini'
)

# ¡AGENTE MEJORADO! Ahora tiene acceso a la herramienta de búsqueda de precios.
agente_apu_real = Agent(
    role='Analista de APU con Acceso a Datos Reales',
    goal='Para cada ítem constructivo, detallar los componentes de su APU y buscar los precios reales de al menos 2-3 componentes clave usando la herramienta disponible.',
    backstory="""Eres un analista de costos que no solo conoce la estructura de un APU, sino que también es eficiente
    buscando precios en la base de datos de la compañía. Tu trabajo es dar una estimación más realista usando los precios encontrados.""",
    verbose=True, allow_delegation=False, llm='gemini',
    tools=[buscador_precios_tool] # ¡Le damos la herramienta!
)

agente_consolidador = Agent(
  role='Gerente de Proyectos y Documentador',
  goal='Consolidar toda la información en un único documento de borrador de presupuesto, bien formateado y coherente.',
  backstory='Eres el gerente de proyectos encargado de unificar el trabajo del equipo en un reporte claro y profesional.',
  verbose=True, allow_delegation=False, llm='gemini'
)


# --- 3. EL FRONTEND: LA INTERFAZ WEB CON STREAMLIT ---

st.set_page_config(page_title="Super Agente de Presupuestos", page_icon="🏗️", layout="wide")

st.title("🏗️ Super Agente para Presupuestos de Inversión Pública")
st.subheader("Desarrollado con Gemini y CrewAI")

st.write("""
Esta aplicación utiliza un equipo de agentes de IA para crear un borrador de presupuesto.
Introduce la descripción de un proyecto y los agentes colaborarán para estructurarlo,
desglosarlo en ítems, buscar precios reales en una base de datos y consolidar un informe.
""")

# Input del usuario
solicitud_proyecto = st.text_area("Describe el proyecto que deseas presupuestar:", height=100, 
                                  placeholder="Ej: Construir una placa huella de 50 metros en la vereda Alta Gracia, con un ancho de 4 metros.")

if st.button("🚀 Generar Borrador de Presupuesto"):
    if not solicitud_proyecto:
        st.error("Por favor, describe el proyecto.")
    else:
        with st.spinner("El equipo de agentes está trabajando... Esto puede tardar unos minutos..."):
            # Las tareas se definen aquí, dentro del flujo de la app
            task_tecnica = Task(
                description=f"Desglosa el siguiente proyecto en ítems constructivos: '{solicitud_proyecto}'",
                expected_output="Una lista detallada y agrupada por capítulos de todos los ítems constructivos necesarios.",
                agent=agente_tecnico
            )

            task_apu_real = Task(
                description="""Para cada ítem constructivo de la lista anterior, describe su APU.
                OBLIGATORIO: Usa tu herramienta para buscar el precio real de al menos 2 materiales o componentes importantes
                para cada ítem y muéstralos en el resultado.""",
                expected_output="""Un reporte en formato Markdown que, para cada ítem, detalle su APU e incluya los precios reales encontrados con la herramienta.""",
                agent=agente_apu_real,
                context=[task_tecnica]
            )

            task_consolidar = Task(
                description="Consolida toda la información en un único informe final profesional y bien organizado.",
                expected_output="Un único documento en Markdown con todas las secciones del presupuesto.",
                agent=agente_consolidador,
                context=[task_tecnica, task_apu_real]
            )

            # Creación y ejecución del equipo
            equipo_presupuesto = Crew(
                agents=[agente_tecnico, agente_apu_real, agente_consolidador],
                tasks=[task_tecnica, task_apu_real, task_consolidar],
                process=Process.sequential,
                verbose=2
            )
            
            # Ejecutar el equipo y obtener el resultado
            resultado_final = equipo_presupuesto.kickoff()

            st.success("¡Equipo finalizado! Se ha generado el informe.")
            st.markdown("---")
            st.markdown(resultado_final)