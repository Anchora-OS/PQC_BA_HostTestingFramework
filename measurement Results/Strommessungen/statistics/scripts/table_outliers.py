import pandas as pd
import numpy as np
import glob
import os

def load_all_timing_data():
    all_data = []
    board_files = glob.glob("Messresultate */Messresultate Board*.csv")
    board_files = [f for f in board_files if '\\outdated\\' not in f and '/outdated/' not in f]

    for file_path in board_files:
        try:
            df = pd.read_csv(file_path)
            required_cols = {'algorithm', 'stage', 'run', 'time_us'}
            if not required_cols.issubset(df.columns):
                continue

            df = df[['algorithm', 'stage', 'run', 'time_us']].copy()
            df['algorithm'] = df['algorithm'].replace('RSA', 'RSA PSS')
            df['file'] = os.path.basename(file_path)
            df['time_ms'] = df['time_us'] / 1000.0
            df['run'] = pd.to_numeric(df['run'], errors='coerce')
            df = df.dropna(subset=['run', 'time_ms'])
            df['run'] = df['run'].astype(int)
            all_data.append(df)
        except Exception as e:
            print(f"Fehler beim Lesen von {file_path}: {e}")

    if not all_data:
        return pd.DataFrame()

    return pd.concat(all_data, ignore_index=True)


def analyze_thesis_data():
    try:
        df = load_all_timing_data()

        if df.empty:
            print("Keine Zeitmessungsdateien gefunden.")
            return

        total_df = (
            df.groupby(['algorithm', 'file', 'run'], as_index=False)['time_ms']
            .sum()
            .rename(columns={'time_ms': 'total_time_ms'})
        )

        total_grouped = total_df.groupby('algorithm')
        for algo, group_df in total_grouped:
            times = group_df['total_time_ms'].dropna()

            if len(times) == 0:
                continue

            median = times.median()
            mean = times.mean()
            std_dev = times.std()
            min_val = times.min()
            max_val = times.max()
            spread = max_val - min_val

            Q1 = times.quantile(0.25)
            Q3 = times.quantile(0.75)
            IQR = Q3 - Q1
            lower_bound = Q1 - 1.5 * IQR
            upper_bound = Q3 + 1.5 * IQR

            outlier_mask = (group_df['total_time_ms'] < lower_bound) | (group_df['total_time_ms'] > upper_bound)
            outliers = group_df[outlier_mask].sort_values('total_time_ms')
            num_outliers = len(outliers)

            print(f"--- {algo} | Total duration per run ---")
            print(f"Measurements: {len(times)}")
            print(f"Median:       {median:.3f} ms")
            print(f"Mean:         {mean:.3f} ms")
            print(f"Spread:       {spread:.3f} ms (Min: {min_val:.3f} to Max: {max_val:.3f})")
            print(f"Std Dev:      {std_dev:.3f} ms")
            print(f"Outliers:     {num_outliers} runs outside normal range")
            if num_outliers > 0:
                print("Outlier details:")
                for _, row in outliers.iterrows():
                    print(
                        f"  - file={row['file']}, run={int(row['run'])}, total_time={row['total_time_ms']:.3f} ms"
                    )
            print("-" * 50)

        grouped = df.groupby(['algorithm', 'stage'])
        
        for (algo, stage), group_df in grouped:
            times = group_df['time_ms'].dropna()
            
            if len(times) == 0:
                continue
                
            median = times.median()
            mean = times.mean()
            std_dev = times.std()
            min_val = times.min()
            max_val = times.max()
            spread = max_val - min_val
            
            Q1 = times.quantile(0.25)
            Q3 = times.quantile(0.75)
            IQR = Q3 - Q1
            lower_bound = Q1 - 1.5 * IQR
            upper_bound = Q3 + 1.5 * IQR
            
            outlier_mask = (group_df['time_ms'] < lower_bound) | (group_df['time_ms'] > upper_bound)
            outliers = group_df[outlier_mask].sort_values('time_ms')
            num_outliers = len(outliers)
            
            print(f"--- {algo} | Stage: {stage} ---")
            print(f"Measurements: {len(times)}")
            print(f"Median:       {median:.3f} ms")
            print(f"Spread:       {spread:.3f} ms (Min: {min_val:.3f} to Max: {max_val:.3f})")
            print(f"Std Dev:      {std_dev:.3f} ms")
            print(f"Outliers:     {num_outliers} runs outside normal range")
            if num_outliers > 0:
                print("Outlier details:")
                for _, row in outliers.iterrows():
                    print(
                        f"  - file={row['file']}, run={int(row['run'])}, time={row['time_ms']:.3f} ms"
                    )
            print("-" * 50)
            
    except Exception as e:
        print(f"Fehler beim Verarbeiten der Datei: {e}")

if __name__ == "__main__":
    analyze_thesis_data()