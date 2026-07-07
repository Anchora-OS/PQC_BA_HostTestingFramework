import pandas as pd
import matplotlib.pyplot as plt
import numpy as np
import glob
import os

plt.style.use('seaborn-v0_8-whitegrid')
plt.rcParams.update({
    'font.family': 'sans-serif',
    'font.sans-serif': ['Arial', 'DejaVu Sans'],
    'axes.titlesize': 20,
    'axes.labelsize': 18,
    'xtick.labelsize': 16,
    'ytick.labelsize': 16,
    'legend.fontsize': 15,
    'figure.titlesize': 20,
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
                        
                    print(f"{filename}: Min={min_curr:.1f}mA, Max={max_curr:.1f}mA, Schwelle={threshold:.1f}mA -> Aktiv={avg_current_ma:.1f}mA")
                        
                    results.append({'algorithm': alg, 'avg_current_ma': avg_current_ma})

        except Exception as e:
            print(f"Fehler bei {filename}: {e}")

    df_out = pd.DataFrame(results)
    if df_out.empty: return pd.DataFrame()
    return df_out.groupby('algorithm')['avg_current_ma'].median().reset_index()


def get_charge_from_time_and_current():
    df_time = get_time_data()
    df_current = get_avg_active_current()
    
    if df_time.empty or df_current.empty: return pd.DataFrame()
    
    df = pd.merge(df_time, df_current, on='algorithm')
    df['charge_mas'] = (df['avg_current_ma'] * df['time_ms']) / 1000
    return df

def create_tradeoff_plot():
    df_merged = get_charge_from_time_and_current()

    if df_merged.empty:
        print("Error: Problem beim zusammenführen der Daten.")
        return
    
    print(df_merged[['algorithm', 'time_ms', 'avg_current_ma', 'charge_mas']].to_string(index=False))

    colors = {
        'ECDSA': '#3498db', 'ECDH': '#f39c12',
        'FIPS203': '#2ecc71', 'FIPS204': '#e74c3c',
        'FIPS205': '#9b59b6', 'RSA PSS': '#34495e'
    }
    cloud_colors = {
        'ECDSA': '#3498db', 'RSA PSS': '#9b59b6', 'ECDH': '#f39c12'
    }
    shapes = {
        'ECDH': '^', 'FIPS203': '^',
        'ECDSA': 's', 'FIPS204': 's',
        'RSA PSS': 'D', 'FIPS205': 'D'
    }

    fig, ax = plt.subplots(figsize=(14, 10))
    kems = ['ECDH', 'FIPS203']

    migration_pairs = [
        ('ECDH', 'FIPS203', 'KEM Group\n(ECDH / ML-KEM)'),
        ('ECDSA', 'FIPS204', 'DSA Group\n(ECDSA / ML-DSA)'),
        ('RSA PSS', 'FIPS205', 'Hash DSA Group\n(RSA / SLH-DSA)')
    ]

    for classic, pqc, label in migration_pairs:
        algs = df_merged['algorithm'].values
        if classic in algs and pqc in algs:
            c_data = df_merged[df_merged['algorithm'] == classic].iloc[0]
            p_data = df_merged[df_merged['algorithm'] == pqc].iloc[0]

            x_vals = [c_data['time_ms'], p_data['time_ms']]
            y_vals = [c_data['charge_mas'], p_data['charge_mas']]
            color = cloud_colors.get(classic, 'gray')

            for i in range(35):
                lw = 120 * (1 - (i / 35))
                ax.plot(x_vals, y_vals, color=color, alpha=0.012,
                        linewidth=lw, solid_capstyle='round', zorder=1)

            mid_x = np.sqrt(c_data['time_ms'] * p_data['time_ms'])
            mid_y = np.sqrt(c_data['charge_mas'] * p_data['charge_mas'])

            ax.annotate(label, xy=(mid_x, mid_y),
                        xytext=(0, 60), textcoords='offset points',
                        ha='center', va='bottom', fontsize=14, fontweight='bold',
                        bbox=dict(boxstyle="square,pad=0.6", fc=color, ec="none", alpha=0.35),
                        arrowprops=dict(arrowstyle="-", color=color, alpha=0.6, lw=2.5),
                        zorder=4)

    for _, row in df_merged.iterrows():
        alg = row['algorithm']
        marker = shapes.get(alg, 'o')
        size = 80 if alg in kems else 60

        ax.scatter(row['time_ms'], row['charge_mas'],
               color='white', marker=marker, s=size,
               edgecolor=colors.get(alg, 'black'), linewidth=1.8, zorder=5)
        ax.annotate(alg, (row['time_ms'], row['charge_mas']),
                xytext=(10, 0), textcoords='offset points',
                fontsize=12, color='#333333', va='center', zorder=10)

    ax.set_xscale('log')
    ax.set_yscale('log')
    
    ax.set_xlabel('Execution Time (ms) [logarithmic scale]', fontsize=16, fontweight='bold')
    ax.set_ylabel('Electric Charge Consumption (mAs) [logarithmic scale]', fontsize=16, fontweight='bold')

    from matplotlib.lines import Line2D
    legend_elements = [
        Line2D([0], [0], marker='s', color='w', label='Signatures (ECC Pair)',
               markerfacecolor='white', markeredgecolor='#555555', markeredgewidth=1.5, markersize=8),
        Line2D([0], [0], marker='D', color='w', label='Signatures (RSA Pair)',
               markerfacecolor='white', markeredgecolor='#555555', markeredgewidth=1.5, markersize=8),
        Line2D([0], [0], marker='^', color='w', label='Key Exchange (KEM Pair)',
               markerfacecolor='white', markeredgecolor='#555555', markeredgewidth=1.5, markersize=9)
    ]
    ax.legend(handles=legend_elements, loc='lower right', fontsize=14, framealpha=1, edgecolor='black')

    ax.grid(True, which="major", ls="-", alpha=0.5, color='#777777', linewidth=1.2, zorder=2)
    ax.grid(True, which="minor", ls="--", alpha=0.3, color='#aaaaaa', linewidth=0.8, zorder=2)

    plt.tight_layout()
    output_path = "statistics/rendered_plots/plot_tradeoff_charge.pdf"
    plt.savefig(output_path, format="pdf", bbox_inches='tight')

if __name__ == "__main__":
    create_tradeoff_plot()