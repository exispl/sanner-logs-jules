import pandas as pd
import os

def test_data_processing():
    file_path = "input_files/POMB0000_001_V.txt"
    if not os.path.exists(file_path):
        print(f"Skipping test, file not found: {file_path}")
        return

    # Same logic as app.py
    try:
        df = pd.read_csv(file_path, sep=';', encoding='latin1')

        # Date parsing
        df['Buchungsdatum_dt'] = pd.to_datetime(df['Buchungsdatum'], format='%d.%m.%Y %H:%M:%S', errors='coerce')
        assert not df['Buchungsdatum_dt'].isnull().all(), "Date parsing failed completely"

        # Numeric parsing
        numeric_cols = ['Gutmenge', 'Ausschuss', 'Prod.Zeit(Min.)', 'Stillst.Zeit(Min.)']
        for col in numeric_cols:
            if col in df.columns and df[col].dtype == object:
                df[col] = df[col].str.replace(',', '.').apply(pd.to_numeric, errors='coerce')
            if col in df.columns:
                df[col] = df[col].fillna(0)

        # Check numeric conversion
        assert pd.api.types.is_numeric_dtype(df['Gutmenge']), "Gutmenge should be numeric"

        # Process Data logic
        df = df.sort_values(by=['Anwender', 'Buchungsdatum_dt'])
        df['Time_Diff'] = df.groupby('Anwender')['Buchungsdatum_dt'].diff()
        df['Time_Diff_Min'] = df['Time_Diff'].dt.total_seconds() / 60.0

        # Check if Time_Diff_Min has values
        valid_diffs = df['Time_Diff_Min'].notnull().sum()
        print(f"Calculated {valid_diffs} time differences.")

        # Bulk detection check
        df['Tryb_Ksiegowania'] = df['Time_Diff_Min'].apply(lambda x: 'Seryjne (Bulk)' if x is not None and x < 2 else 'Regularne')
        bulk_count = (df['Tryb_Ksiegowania'] == 'Seryjne (Bulk)').sum()
        print(f"Detected {bulk_count} bulk bookings.")

        print("Test Passed!")

    except Exception as e:
        print(f"Test Failed: {e}")
        raise e

if __name__ == "__main__":
    test_data_processing()
