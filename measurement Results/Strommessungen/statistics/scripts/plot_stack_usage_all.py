import pandas as pd
import matplotlib.pyplot as plt
import numpy as np
import os

plt.style.use('seaborn-v0_8-whitegrid')
plt.rcParams.update({
    'font.family': 'sans-serif',
    'font.sans-serif': ['Arial', 'DejaVu Sans'],
    'axes.labelsize': 12,
    'axes.titlesize': 14,
    'figure.dpi': 150
})

colors = {
    'ECDSA': '#3498db', 'ECDH': '#f39c12',
    'FIPS203': '#2ecc71', 'FIPS204': '#e74c3c',
    'FIPS205': '#9b59b6', 'RSA PSS': '#34495e'
}

def create_combined_stack_plot():
    try:
        df = pd.read_csv('Messresultate Memory/memory_results.csv')
    except FileNotFoundError:
        print("Fehler: 'memory_results.csv' nicht gefunden.")
        return

    df = df[df['Algorithm'] != 'Unknown'].copy()
    
    name_mapping = {
        'FIPS 203': 'ML-KEM\n(FIPS 203)',
        'FIPS 204': 'ML-DSA\n(FIPS 204)',
        'FIPS 205': 'SLH-DSA\n(FIPS 205)',
        'RSA': 'RSA PSS'
    }
    df['Algorithm'] = df['Algorithm'].replace(name_mapping)
    df['Peak Stack (KB)'] = df['Peak Stack (Bytes)'] / 1024.0

    kems = df[df['Algorithm'].isin(['ECDH', 'ML-KEM\n(FIPS 203)'])].copy()
    kems['Order'] = kems['Algorithm'].map({'ECDH': 0, 'ML-KEM\n(FIPS 203)': 1})
    kems = kems.sort_values('Order')
    
    sigs = df[df['Algorithm'].isin(['ECDSA', 'ML-DSA\n(FIPS 204)', 'SLH-DSA\n(FIPS 205)', 'RSA PSS'])].copy()
    sigs['Order'] = sigs['Algorithm'].map({'ECDSA': 0, 'ML-DSA\n(FIPS 204)': 1, 'RSA PSS': 3, 'SLH-DSA\n(FIPS 205)': 2})
    sigs = sigs.sort_values('Order')

    combined_df = pd.concat([kems, sigs], ignore_index=True)

    fig, ax = plt.subplots(figsize=(10, 5))
    
    x_positions = np.arange(len(combined_df))
    bar_colors = [
        colors['ECDH'] if alg == 'ECDH' else
        colors['FIPS203'] if alg == 'ML-KEM\n(FIPS 203)' else
        colors['ECDSA'] if alg == 'ECDSA' else
        colors['FIPS204'] if alg == 'ML-DSA\n(FIPS 204)' else
        colors['RSA PSS'] if alg == 'RSA PSS' else
        colors['FIPS205'] if alg == 'SLH-DSA\n(FIPS 205)' else
        '#999999'
        for alg in combined_df['Algorithm']
    ]
    bars = ax.bar(x_positions, combined_df['Peak Stack (KB)'], color=bar_colors, edgecolor='black', width=0.6)
    
    for bar, alg in zip(bars, combined_df['Algorithm']):
        height = bar.get_height()
        ax.annotate(f'{height:.1f} KB',
                    xy=(bar.get_x() + bar.get_width() / 2, height),
                    xytext=(0, 6),
                    textcoords="offset points",
                    ha='center', va='bottom',
                    fontsize=9, fontweight='bold')

    ax.set_ylabel('Peak Stack Usage (KB)', fontweight='bold')
    ax.set_xticks(x_positions)
    ax.set_xticklabels(combined_df['Algorithm'], fontweight='bold')

    ax.grid(True, axis='y', linestyle='--', alpha=0.7)
    plt.ylim(0, combined_df['Peak Stack (KB)'].max() * 1.15)

    plt.tight_layout()
    
    out_dir = "statistics/rendered_plots"
    os.makedirs(out_dir, exist_ok=True)
    out_path = os.path.join(out_dir, 'memory_stack_all.pdf')
    plt.savefig(out_path, format="pdf", bbox_inches='tight')

if __name__ == "__main__":
    create_combined_stack_plot()