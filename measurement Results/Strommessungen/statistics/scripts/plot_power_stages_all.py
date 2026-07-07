import pandas as pd
import matplotlib.pyplot as plt
import numpy as np
import glob
import os
from matplotlib.ticker import ScalarFormatter

plt.style.use('seaborn-v0_8-whitegrid')
plt.rcParams.update({
    'font.family': 'sans-serif',
    'font.sans-serif': ['Arial', 'DejaVu Sans'],
    'axes.labelsize': 12,
    'axes.titlesize': 14,
    'figure.dpi': 150
})

CURRENT_MAPPINGS = {
    'ECDSA': 47.56,
    'ML-DSA\n(FIPS 204)': 42.11,
    'RSA PSS': 49.72,
    'SLH-DSA\n(FIPS 205)': 48.55,
    'ECDH': 39.36,
    'ML-KEM\n(FIPS 203)': 40.70
}

def extract_median_times():
    board_files = glob.glob("Messresultate */Messresultate Board*.csv")
    if not board_files:
        print("Keine Board-CSV Dateien gefunden!")
        return pd.DataFrame()

    df_list = []
    for f in board_files:
        try:
            df = pd.read_csv(f)
            df['algorithm'] = df['algorithm'].replace('RSA', 'RSA PSS')
            df_list.append(df)
        except Exception as e:
            print(f"Fehler beim Lesen von {f}: {e}")

    full_df = pd.concat(df_list, ignore_index=True)
    full_df['time_ms'] = full_df['time_us'] / 1000.0
    median_df = full_df.groupby(['algorithm', 'stage'])['time_ms'].median().reset_index()
    
    return median_df

def get_time_for_stage(df, algo, stage_substring):
    """Sucht dynamisch die Zeit für einen Algorithmus und einen Stage-Namensteil heraus"""
    mask = (df['algorithm'] == algo) & (df['stage'].str.contains(stage_substring, case=False, na=False))
    result = df[mask]
    if not result.empty:
        return result['time_ms'].values[0]
    return 0.0

def build_plot_data(df_medians):
    data_signatures = {
        'Algorithms': ['ECDSA', 'ML-DSA\n(FIPS 204)',  'SLH-DSA\n(FIPS 205)', 'RSA PSS'],
        'stage1': [
            get_time_for_stage(df_medians, 'ECDSA', 'key_generation'),
            get_time_for_stage(df_medians, 'FIPS204', 'key_generation'),
            get_time_for_stage(df_medians, 'FIPS205', 'key_generation'),
            get_time_for_stage(df_medians, 'RSA PSS', 'key_generation')
        ],
        'stage2': [
            get_time_for_stage(df_medians, 'ECDSA', 'sign'),
            get_time_for_stage(df_medians, 'FIPS204', 'sign'),
            get_time_for_stage(df_medians, 'FIPS205', 'sign'),
            get_time_for_stage(df_medians, 'RSA PSS', 'sign')
        ],
        'stage3': [
            get_time_for_stage(df_medians, 'ECDSA', 'verify'),
            get_time_for_stage(df_medians, 'FIPS204', 'verify'),
            get_time_for_stage(df_medians, 'FIPS205', 'verify'),
            get_time_for_stage(df_medians, 'RSA PSS', 'verify')
        ]
    }

    data_kems = {
        'Algorithms': ['ECDH', 'ML-KEM\n(FIPS 203)'],
        'stage1': [
            get_time_for_stage(df_medians, 'ECDH', 'keypair'),
            get_time_for_stage(df_medians, 'FIPS203', 'keypair')
        ],
        'stage2': [
            get_time_for_stage(df_medians, 'ECDH', 'exchange'),
            get_time_for_stage(df_medians, 'FIPS203', 'exchange')
        ],
        'stage3': [
            get_time_for_stage(df_medians, 'ECDH', 'shared secret'),
            get_time_for_stage(df_medians, 'FIPS203', 'shared secret')
        ]
    }
    
    return data_signatures, data_kems

def ms_to_mas(time_ms, algo_name):
    return (time_ms * CURRENT_MAPPINGS[algo_name]) / 1000.0


def print_plot_values(data_dict, title):
    print(f"\n=== {title} ===")
    header = f"{'Algorithm':<24} | {'Stage 1 (mAs)':>14} | {'Stage 2 (mAs)':>14} | {'Stage 3 (mAs)':>14}"
    print(header)
    print("-" * len(header))

    for alg, s1, s2, s3 in zip(
        data_dict['Algorithms'],
        [ms_to_mas(t, algo) for t, algo in zip(data_dict['stage1'], data_dict['Algorithms'])],
        [ms_to_mas(t, algo) for t, algo in zip(data_dict['stage2'], data_dict['Algorithms'])],
        [ms_to_mas(t, algo) for t, algo in zip(data_dict['stage3'], data_dict['Algorithms'])],
    ):
        print(f"{alg:<24} | {s1:14.6f} | {s2:14.6f} | {s3:14.6f}")

    print("-" * len(header))
    totals = [s1 + s2 + s3 for s1, s2, s3 in zip(
        [ms_to_mas(t, algo) for t, algo in zip(data_dict['stage1'], data_dict['Algorithms'])],
        [ms_to_mas(t, algo) for t, algo in zip(data_dict['stage2'], data_dict['Algorithms'])],
        [ms_to_mas(t, algo) for t, algo in zip(data_dict['stage3'], data_dict['Algorithms'])],
    )]
    for alg, total in zip(data_dict['Algorithms'], totals):
        print(f"{alg:<24} | {'TOTAL':>14} | {total:14.6f} mAs")
    print()


def print_stage_percentages(data_dict, title):
    print(f"=== {title} - Stage Percentage Summary ===")
    header = f"{'Algorithm':<24} | {'Stage 1 %':>10} | {'Stage 2 %':>10} | {'Stage 3 %':>10}"
    print(header)
    print("-" * len(header))

    stage1_vals = [ms_to_mas(t, algo) for t, algo in zip(data_dict['stage1'], data_dict['Algorithms'])]
    stage2_vals = [ms_to_mas(t, algo) for t, algo in zip(data_dict['stage2'], data_dict['Algorithms'])]
    stage3_vals = [ms_to_mas(t, algo) for t, algo in zip(data_dict['stage3'], data_dict['Algorithms'])]

    for alg, s1, s2, s3 in zip(data_dict['Algorithms'], stage1_vals, stage2_vals, stage3_vals):
        total = s1 + s2 + s3
        if total <= 0:
            print(f"{alg:<24} | {'0.0%':>10} | {'0.0%':>10} | {'0.0%':>10}")
            continue
        p1 = (s1 / total) * 100.0
        p2 = (s2 / total) * 100.0
        p3 = (s3 / total) * 100.0
        print(f"{alg:<24} | {p1:9.1f}% | {p2:9.1f}% | {p3:9.1f}%")

    print("-" * len(header))
    print()

def create_grouped_bar_chart(data_dict, filename, display_labels):
    algs = data_dict['Algorithms']
    x = np.arange(len(algs))
    width = 0.25

    stage1 = [ms_to_mas(t, algo) for t, algo in zip(data_dict['stage1'], data_dict['Algorithms'])]
    stage2 = [ms_to_mas(t, algo) for t, algo in zip(data_dict['stage2'], data_dict['Algorithms'])]
    stage3 = [ms_to_mas(t, algo) for t, algo in zip(data_dict['stage3'], data_dict['Algorithms'])]

    print_plot_values(data_dict, f"Plotwerte für {filename}")

    fig, ax = plt.subplots(figsize=(10, 5)) 

    rects1 = ax.bar(x - width, stage1, width, label=display_labels[0], color='#34495e', edgecolor='black')
    rects2 = ax.bar(x, stage2, width, label=display_labels[1], color='#e74c3c', edgecolor='black')
    rects3 = ax.bar(x + width, stage3, width, label=display_labels[2], color='#3498db', edgecolor='black')

    def autolabel(rects):
        for rect in rects:
            height = rect.get_height()
            if height == 0: continue
            label_str = f'{height:.4f}' if height < 0.1 else f'{height:.2f}'
            ax.annotate(label_str,
                        xy=(rect.get_x() + rect.get_width() / 2, height),
                        xytext=(0, 4),  
                        textcoords="offset points",
                        ha='center', va='bottom',
                        fontsize=8, fontweight='bold')

    autolabel(rects1)
    autolabel(rects2)
    autolabel(rects3)

    ax.set_ylabel('Electric Charge Consumption (mAs) [logarithmic scale]', fontsize=10, fontweight='bold')
    ax.set_xticks(x)
    ax.set_xticklabels(algs, fontweight='bold')
    
    ax.set_yscale('log')
    formatter = ScalarFormatter()
    formatter.set_scientific(False) 
    ax.yaxis.set_major_formatter(formatter)
    
    ax.grid(True, axis='y', linestyle='--', alpha=0.7)
    ax.legend(loc='upper center', bbox_to_anchor=(0.5, -0.15), ncol=3, frameon=True, shadow=True)

    plt.ylim(top=max(stage1 + stage2 + stage3) * 5) 
    plt.tight_layout()
    
    out_dir = "statistics/rendered_plots"
    os.makedirs(out_dir, exist_ok=True)
    out_path = os.path.join(out_dir, filename)
    plt.savefig(out_path, format="pdf", bbox_inches='tight')
    print(f"Plot erfolgreich gespeichert: {out_path}")

if __name__ == "__main__":
    df_medians = extract_median_times()
    
    if not df_medians.empty:
        data_sigs, data_kems = build_plot_data(df_medians)
        
        create_grouped_bar_chart(
            data_sigs, 
            'energy_stages_signatures.pdf',
            ['Key Generation', 'Signing', 'Verification']
        )
        print_stage_percentages(data_sigs, 'Signatures')
        
        create_grouped_bar_chart(
            data_kems, 
            'energy_stages_kems.pdf',
            ['Key Generation', 'Encapsulation\n(ECDH: Key Exchange)', 'Decapsulation\n(ECDH: Compute Secret)']
        )
        print_stage_percentages(data_kems, 'KEMs')