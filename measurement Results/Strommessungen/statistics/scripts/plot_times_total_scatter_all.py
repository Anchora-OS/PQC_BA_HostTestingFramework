import pandas as pd
import matplotlib.pyplot as plt
import numpy as np
import os
import glob

plt.style.use('seaborn-v0_8-whitegrid')
plt.rcParams.update({'font.family': 'sans-serif', 'figure.dpi': 300})

def load_total_times():
    all_data = []
    board_files = glob.glob("Messresultate */Messresultate Board*.csv")
    board_files = [f for f in board_files if '\\outdated\\' not in f and '/outdated/' not in f]
    
    for f in board_files:
        try:
            df = pd.read_csv(f)
            df['algorithm'] = df['algorithm'].replace('RSA', 'RSA PSS')
            filename = os.path.basename(f)
            df['file'] = filename
            df['run'] = df['run'].astype(float).astype(int)
            total_runs = df.groupby(['algorithm', 'file', 'run'])['time_us'].sum().reset_index()
            total_runs['time_ms'] = total_runs['time_us'] / 1000
            
            all_data.append(total_runs[['algorithm', 'time_ms']])
        except Exception as e:
            print(f"Error loading {f}: {e}")
            
    return pd.concat(all_data, ignore_index=True) if all_data else pd.DataFrame()

def plot_total_scatter(df):
    if df.empty:
        print("No data found.")
        return
        
    algorithms = [alg for alg in ['ECDH', 'FIPS203', 'ECDSA', 'FIPS204', 'FIPS205', 'RSA PSS'] if alg in df['algorithm'].unique()]
    
    colors = {
        'ECDSA': '#1f77b4', 'ECDH': '#ff7f0e',
        'FIPS203': '#2ca02c', 'FIPS204': '#d62728', 
        'FIPS205': '#9467bd', 'RSA PSS': '#8c564b'
    }
    
    unit = 'ms'
    unit_divisor = 1
    decimals = 3
    
    plt.figure(figsize=(12, 8))
    
    for i, alg in enumerate(algorithms):
        data = df[df['algorithm'] == alg]['time_ms']
        if data.empty: continue
        
        jitter = np.random.normal(i, 0.1, size=len(data))
        
        plt.scatter(jitter, data, color=colors.get(alg, 'gray'), 
                    s=25, alpha=0.5, edgecolors='black', linewidth=0.5, label=alg)
        
        median_val = data.median()
        plt.hlines(median_val, i-0.2, i+0.2, colors='black', linestyles='solid', linewidth=2)
        
        label = f'{median_val / unit_divisor:.2f} {unit}'
        plt.text(i + 0.35, median_val, label, ha='left', va='center', fontsize=9, fontweight='bold')

    plt.yscale('log')
    plt.xticks(range(len(algorithms)), algorithms, rotation=45)
    
    plt.xlabel("Algorithm", fontweight='bold')
    plt.ylabel("Total Execution Time (ms) [logarithmic scale]", fontweight='bold')
    
    plt.grid(True, which="both", ls="-", alpha=0.3)
    plt.tight_layout()
    
    output_path = "statistics/rendered_plots/plot_total_time_scatter_clouds.pdf"
    plt.savefig(output_path, format="pdf", bbox_inches='tight')

if __name__ == "__main__":
    df = load_total_times()
    plot_total_scatter(df)
