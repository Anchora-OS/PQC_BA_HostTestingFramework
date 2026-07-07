import pandas as pd
import matplotlib.pyplot as plt
import numpy as np
import glob
import os

plt.style.use('seaborn-v0_8-whitegrid')
plt.rcParams.update({
    'font.family': 'sans-serif',
    'font.sans-serif': ['Arial', 'DejaVu Sans'],
    'axes.labelsize': 12,
    'figure.dpi': 150
})


def find_header_row(filepath):
    with open(filepath, 'r', encoding='utf-8', errors='ignore') as f:
        for i, line in enumerate(f):
            line_lower = line.lower().strip()
            if (line_lower.startswith('time') or 
                line_lower.startswith('#time') or 
                'current' in line_lower):
                return i
    return 0

def detect_algorithm(filename):
    for alg in ['ECDSA', 'FIPS204', 'FIPS205', 'RSA', 'ECDH', 'FIPS203']:
        if alg in filename:
            return 'RSA PSS' if alg == 'RSA' else alg
    return None


def get_time_data():
    results = []
    board_files = glob.glob("Messresultate */Messresultate Board*.csv")

    for f in board_files:
        try:
            df = pd.read_csv(f)
            df['algorithm'] = df['algorithm'].replace('RSA', 'RSA PSS')
            df['file'] = os.path.basename(f)
            df['run'] = df['run'].astype(float).astype(int)
            total_runs = df.groupby(['algorithm', 'file', 'run'])['time_us'].sum().reset_index()
            results.append(total_runs)
        except Exception:
            pass

    if not results: return pd.DataFrame()
    full_df = pd.concat(results, ignore_index=True)
    full_df['time_ms'] = full_df['time_us'] / 1000
    return full_df.groupby('algorithm')['time_ms'].median().reset_index()

def get_avg_active_current():
    results = []
    all_files = glob.glob("Messresultate */*.csv")
    all_files = [f for f in all_files if 'outdated' not in f and 'Bilder' not in f]

    for f in all_files:
        filename = os.path.basename(f)
        alg = detect_algorithm(filename)
        if not alg: continue

        try:
            if 'Joul' in filename or 'Pwer' in filename or 'Power' in filename:
                header_idx = find_header_row(f)
                df = pd.read_csv(f, header=header_idx)
                df.columns = df.columns.str.lstrip('#').str.strip()
                
                curr_col = next((c for c in df.columns if 'current' in c.lower()), None)
                if curr_col:
                    df[curr_col] = pd.to_numeric(df[curr_col], errors='coerce')
                    df = df.dropna(subset=[curr_col])
                    
                    currents_ma = df[curr_col] * 1000 
                    
                    min_curr = currents_ma.min()
                    max_curr = currents_ma.max()
                    
                    threshold = min_curr + ((max_curr - min_curr) / 2)
                    
                    active_mask = currents_ma > threshold
                    
                    if active_mask.any():
                        avg_current_ma = currents_ma[active_mask].mean()
                    else:
                        avg_current_ma = currents_ma.mean()
                        
                    results.append({'algorithm': alg, 'avg_current_ma': avg_current_ma})

        except Exception as e:
            print(f"Fehler bei {filename}: {e}")

    df_out = pd.DataFrame(results)
    if df_out.empty: return pd.DataFrame()
    return df_out.groupby('algorithm')['avg_current_ma'].median().reset_index()

def get_charge_data():
    df_time = get_time_data()
    df_current = get_avg_active_current()
    
    if df_time.empty or df_current.empty: return pd.DataFrame()
    
    df = pd.merge(df_time, df_current, on='algorithm')
    df['charge_mas'] = (df['avg_current_ma'] * df['time_ms']) / 1000
    return df


def create_charge_plots(df):
    if df.empty:
        print("Keine Ladungsdaten gefunden!")
        return

    colors = {
        'ECDSA': '#3498db', 'ECDH': '#f39c12',
        'FIPS203': '#2ecc71', 'FIPS204': '#e74c3c', 
        'FIPS205': '#9b59b6', 'RSA PSS': '#34495e'
    }

    kem_algs = ['ECDH', 'FIPS203']
    kem_df = df[df['algorithm'].isin(kem_algs)]
    
    if not kem_df.empty:
        plt.figure(figsize=(8, 6))
        bars = plt.bar(kem_df['algorithm'], kem_df['charge_mas'], 
                       color=[colors.get(x, '#333') for x in kem_df['algorithm']],
                       edgecolor='black', linewidth=1.5, alpha=0.9)
        
        plt.ylabel('Electric Charge Consumption (mAs) [logarithmic scale]', fontweight='bold')
        plt.yscale('log')
        plt.grid(True, axis='y', ls="-", alpha=0.3)
        
        for bar in bars:
            yval = bar.get_height()
            if pd.notna(yval) and yval > 0:
                plt.text(bar.get_x() + bar.get_width()/2, yval * 1.3, 
                         f"{yval:.3f} mAs" if yval < 1 else f"{yval:.2f} mAs", 
                         ha='center', va='bottom', fontweight='bold', fontsize=11)
            
        plt.tight_layout()
        output_path = "statistics/rendered_plots/plot_charge_kems.pdf"
        plt.savefig(output_path, format="pdf", bbox_inches='tight')

    sig_algs = ['ECDSA', 'FIPS204', 'FIPS205', 'RSA PSS']
    sig_df = df[df['algorithm'].isin(sig_algs)].set_index('algorithm').reindex(sig_algs).reset_index()
    
    if not sig_df.empty:
        plt.figure(figsize=(10, 6))
        bars = plt.bar(sig_df['algorithm'], sig_df['charge_mas'], 
                       color=[colors.get(x, '#333') for x in sig_df['algorithm']],
                       edgecolor='black', linewidth=1.5, alpha=0.9)
        
        plt.ylabel('Electric Charge Consumption (mAs) [logarithmic scale]', fontweight='bold')
        plt.yscale('log')
        plt.grid(True, axis='y', ls="-", alpha=0.3)
        
        for bar in bars:
            yval = bar.get_height()
            if pd.notna(yval) and yval > 0:
                plt.text(bar.get_x() + bar.get_width()/2, yval * 1.3, 
                         f"{yval:.2f} mAs", ha='center', va='bottom', fontweight='bold', fontsize=11)
            
        plt.tight_layout()
        output_path = "statistics/rendered_plots/plot_charge_signatures.pdf"
        plt.savefig(output_path, format="pdf", bbox_inches='tight')

if __name__ == "__main__":
    df_charge = get_charge_data()
    
    if not df_charge.empty:
        print("\nFinale Ladungs-Werte für Plots")
        print(df_charge[['algorithm', 'charge_mas']].to_string(index=False))
        create_charge_plots(df_charge)
    else:
        print("Es konnten keine Daten verarbeitet werden.")