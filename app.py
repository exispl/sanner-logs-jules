import streamlit as st
import pandas as pd
import plotly.express as px
import os
from datetime import datetime

# Page config
st.set_page_config(page_title="Analiza Produkcji Guardus", layout="wide")

# --- HELPER FUNCTIONS ---

@st.cache_data
def load_data(file_path_or_buffer):
    try:
        # Read CSV with semicolon delimiter
        df = pd.read_csv(file_path_or_buffer, sep=';', encoding='latin1')

        # Parse Date
        df['Buchungsdatum_dt'] = pd.to_datetime(df['Buchungsdatum'], format='%d.%m.%Y %H:%M:%S', errors='coerce')

        # Handle Numeric Columns
        numeric_cols = ['Gutmenge', 'Ausschuss', 'Prod.Zeit(Min.)', 'Stillst.Zeit(Min.)']
        for col in numeric_cols:
            if col in df.columns and df[col].dtype == object:
                df[col] = df[col].str.replace(',', '.').apply(pd.to_numeric, errors='coerce')

        # Fill NaNs in numeric columns with 0 for safety in calculations
        for col in numeric_cols:
            if col in df.columns:
                df[col] = df[col].fillna(0)

        return df
    except Exception as e:
        st.error(f"Błąd podczas wczytywania pliku: {e}")
        return None

def process_data(df):
    # Sort by User and Date
    df = df.sort_values(by=['Anwender', 'Buchungsdatum_dt'])

    # Calculate Time Difference between consecutive bookings per User
    df['Time_Diff'] = df.groupby('Anwender')['Buchungsdatum_dt'].diff()

    # Convert to minutes
    df['Time_Diff_Min'] = df['Time_Diff'].dt.total_seconds() / 60.0

    # Identify "Bulk Booking" (e.g., less than 2 minutes between bookings)
    df['Tryb_Ksiegowania'] = df['Time_Diff_Min'].apply(lambda x: 'Seryjne (Bulk)' if x is not None and x < 2 else 'Regularne')

    # Identify Shifts (Simple heuristic: morning 6-14, afternoon 14-22, night 22-6)
    def assign_shift(dt):
        if pd.isnull(dt): return "Nieznana"
        h = dt.hour
        if 6 <= h < 14: return "Zmiana 1 (06-14)"
        elif 14 <= h < 22: return "Zmiana 2 (14-22)"
        else: return "Zmiana 3 (22-06)"

    df['Zmiana'] = df['Buchungsdatum_dt'].apply(assign_shift)

    return df

# --- SIDEBAR ---
st.sidebar.title("Ustawienia")
data_source = st.sidebar.radio("Wybierz źródło danych:", ("Wgraj plik ręcznie", "Lokalizacja domyślna"))
api_key = st.sidebar.text_input("Klucz API OpenAI (opcjonalne)", type="password")

df = None

if data_source == "Wgraj plik ręcznie":
    uploaded_file = st.sidebar.file_uploader("Wybierz plik .txt z logami", type=['txt', 'csv'])
    if uploaded_file is not None:
        df = load_data(uploaded_file)
else:
    # Mocking the path for local dev environment if needed, but aiming for C:/...
    default_paths = [
        "C:/guardus/temp/POMB0000_001_V.txt",
        "input_files/POMB0000_001_V.txt" # Fallback for dev
    ]

    for path in default_paths:
        if os.path.exists(path):
            st.sidebar.success(f"Znaleziono plik: {path}")
            df = load_data(path)
            break

    if df is None:
        st.sidebar.warning("Nie znaleziono pliku w domyślnych lokalizacjach.")

# --- MAIN CONTENT ---
st.title("📊 Analiza Produkcji Guardus")

if df is not None:
    # Process Data
    df = process_data(df)

    # --- METRICS ---
    col1, col2, col3, col4 = st.columns(4)
    with col1:
        st.metric("Całkowita Ilość Dobra", f"{df['Gutmenge'].sum():,.0f}")
    with col2:
        st.metric("Całkowite Braki", f"{df['Ausschuss'].sum():,.0f}")
    with col3:
        scrap_rate = (df['Ausschuss'].sum() / (df['Gutmenge'].sum() + df['Ausschuss'].sum())) * 100 if (df['Gutmenge'].sum() + df['Ausschuss'].sum()) > 0 else 0
        st.metric("Współczynnik Braków", f"{scrap_rate:.2f}%")
    with col4:
        # Avg gap excluding bulk (< 2 min)
        avg_gap = df[df['Time_Diff_Min'] > 2]['Time_Diff_Min'].mean()
        st.metric("Śr. czas między zgłoszeniami", f"{avg_gap:.1f} min")

    # --- TABS FOR DIFFERENT VIEWS ---
    tab1, tab2, tab3 = st.tabs(["📈 Wizualizacja Czasowa", "🏆 Rankingi i Statystyki", "📋 Dane Szczegółowe"])

    with tab1:
        # Timeline of Bookings
        st.subheader("Rozkład księgowań w czasie")
        st.markdown("Wykres pokazuje, kiedy pracownicy dokonują wpisów. **Skupiska punktów** oznaczają księgowanie seryjne.")

        fig_timeline = px.scatter(
            df,
            x="Buchungsdatum_dt",
            y="Anwender",
            color="Tryb_Ksiegowania",
            symbol="Zmiana",
            size="Gutmenge",
            hover_data=["VE-Nummer", "Fehlerart", "Time_Diff_Min"],
            title="Oś Czasu Księgowań",
            height=500
        )
        st.plotly_chart(fig_timeline, use_container_width=True)

        # Scrap Analysis specifically
        st.subheader("Analiza Braków (Ausschuss)")
        st.markdown("Czy braki są księgowane tylko na koniec zmiany?")
        scrap_df = df[df['Ausschuss'] > 0]
        if not scrap_df.empty:
            fig_scrap_time = px.scatter(
                scrap_df,
                x="Buchungsdatum_dt",
                y="Anwender",
                size="Ausschuss",
                color="Fehlerart",
                title="Momenty księgowania braków",
                height=400
            )
            st.plotly_chart(fig_scrap_time, use_container_width=True)
        else:
            st.info("Brak zarejestrowanych braków w tym zbiorze danych.")

    with tab2:
        col_chart1, col_chart2 = st.columns(2)

        with col_chart1:
            st.subheader("Produkcja wg Pracownika")
            prod_by_user = df.groupby("Anwender")['Gutmenge'].sum().reset_index().sort_values(by="Gutmenge", ascending=True)
            fig_prod = px.bar(prod_by_user, x="Gutmenge", y="Anwender", orientation='h')
            st.plotly_chart(fig_prod, use_container_width=True)

        with col_chart2:
            st.subheader("Braki wg Pracownika")
            scrap_by_user = df.groupby("Anwender")['Ausschuss'].sum().reset_index().sort_values(by="Ausschuss", ascending=True)
            fig_scrap = px.bar(scrap_by_user, x="Ausschuss", y="Anwender", orientation='h', color_discrete_sequence=['red'])
            st.plotly_chart(fig_scrap, use_container_width=True)

        st.subheader("Analiza Przerw (Czas bezczynności)")
        st.markdown("Suma czasu (w minutach) między księgowaniami powyżej 10 minut (potencjalne przerwy lub praca bez księgowania).")
        # Sum of gaps > 10 mins
        gaps_df = df[df['Time_Diff_Min'] > 10].groupby('Anwender')['Time_Diff_Min'].sum().reset_index().sort_values(by='Time_Diff_Min', ascending=False)
        fig_gaps = px.bar(gaps_df, x='Time_Diff_Min', y='Anwender', orientation='h', title="Suma długich przerw (>10 min)")
        st.plotly_chart(fig_gaps, use_container_width=True)

    with tab3:
        st.subheader("Tabela Danych")

        # Filters
        col_f1, col_f2 = st.columns(2)
        with col_f1:
            selected_user = st.multiselect("Filtruj po pracowniku", df['Anwender'].unique())
        with col_f2:
            selected_error = st.multiselect("Filtruj po błędzie", df['Fehlerart'].dropna().unique())

        df_display = df.copy()
        if selected_user:
            df_display = df_display[df_display['Anwender'].isin(selected_user)]
        if selected_error:
            df_display = df_display[df_display['Fehlerart'].isin(selected_error)]

        st.dataframe(
            df_display[['VE-Nummer', 'Buchungsdatum_dt', 'Anwender', 'Gutmenge', 'Ausschuss', 'Fehlerart', 'Zmiana', 'Time_Diff_Min', 'Tryb_Ksiegowania']],
            use_container_width=True
        )

    # --- AI AGENT ---
    st.markdown("---")
    st.subheader("🤖 Asystent AI")
    st.markdown("Zadaj pytanie, aby uzyskać analizę, np.: *'Kto ma najwięcej przerw?'*, *'Czy są anomalie w brakach?'*")

    if api_key:
        import openai
        openai.api_key = api_key

        if "messages" not in st.session_state:
            st.session_state.messages = []

        for message in st.session_state.messages:
            with st.chat_message(message["role"]):
                st.markdown(message["content"])

        if prompt := st.chat_input("Wpisz pytanie..."):
            st.session_state.messages.append({"role": "user", "content": prompt})
            with st.chat_message("user"):
                st.markdown(prompt)

            with st.chat_message("assistant"):
                with st.spinner("Analizuję..."):
                    # Prepare summarized context for LLM to avoid token limits
                    # We aggregate stats per user
                    user_stats = df.groupby('Anwender').agg({
                        'Gutmenge': 'sum',
                        'Ausschuss': 'sum',
                        'Time_Diff_Min': ['mean', 'max', 'sum']
                    }).reset_index()
                    user_stats.columns = ['Anwender', 'Total_Good', 'Total_Scrap', 'Avg_Gap', 'Max_Gap', 'Total_Gap_Time']

                    stats_csv = user_stats.to_csv(index=False)
                    general_stats = df.describe().to_string()

                    system_msg = f"""
                    Jesteś ekspertem od analizy produkcji w fabryce (System Guardus).

                    Masz dostęp do podsumowania danych:
                    {stats_csv}

                    Oraz ogólnych statystyk:
                    {general_stats}

                    Kluczowe informacje domenowe:
                    1. "Gutmenge" to dobre sztuki. "Ausschuss" to braki.
                    2. "Time_Diff_Min" to czas od poprzedniego wpisu. Małe wartości (<2 min) to "bulk booking" (seryjne), duże (>10 min) to przerwy.
                    3. Braki są często ważone i wpisywane na koniec zmiany, więc ich czas księgowania może być późny.

                    Pytanie użytkownika: {prompt}

                    Odpowiedz krótko, konkretnie i po polsku. Sugeruj usprawnienia jeśli widzisz problemy (np. dużo przerw, dużo braków u jednej osoby).
                    """

                    try:
                        client = openai.OpenAI(api_key=api_key)
                        response = client.chat.completions.create(
                            model="gpt-3.5-turbo",
                            messages=[
                                {"role": "system", "content": system_msg},
                                {"role": "user", "content": prompt}
                            ]
                        )
                        reply = response.choices[0].message.content
                        st.markdown(reply)
                        st.session_state.messages.append({"role": "assistant", "content": reply})
                    except Exception as e:
                        st.error(f"Błąd API OpenAI: {e}")
    else:
        st.warning("Aby korzystać z Asystenta, podaj klucz API w panelu bocznym.")

else:
    st.info("Proszę wgrać plik lub zapewnić dostęp do ścieżki domyślnej, aby rozpocząć analizę.")
