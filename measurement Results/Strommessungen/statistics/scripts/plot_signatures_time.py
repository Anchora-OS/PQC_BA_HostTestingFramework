import pandas as pd
import matplotlib.pyplot as plt
import os
import glob
import numpy as np

plt.style.use('seaborn-v0_8-whitegrid')
plt.rcParams.update({
    'font.family': 'sans-serif',
    'font.sans-serif': ['Arial', 'DejaVu Sans'],
    'axes.edgecolor': '#333333',
    'axes.labelcolor': '#333333',
    'xtick.color': '#333333',
    'ytick.color': '#333333',
    'axes.titlesize': 20,
    'axes.labelsize': 18,
    'xtick.labelsize': 16,
    'ytick.labelsize': 16,
    'legend.fontsize': 15,
    'figure.titlesize': 20,
    'figure.dpi': 150
})

def load_data():
    all_data = []
    csv_files = glob.glob("Messresultate */Messresultate Board*.csv")
    board_files = [f for f in csv_files if '\\outdated\\' not in f and '/outdated/' not in f]
    for file in board_files:
        try:
            df = pd.read_csv(file)
            if all(col in df.columns for col in ['algorithm', 'stage', 'time_us']):
                all_data.append(df[['algorithm', 'stage', 'time_us']])
        except Exception as e:
            print(f"Error reading {file}: {e}")
    
    if not all_data:
        return None
    df = pd.concat(all_data, ignore_index=True)
    df['algorithm'] = df['algorithm'].replace('RSA', 'RSA PSS')
    return df

def create_refined_time_plot(df):
    target_order = ['ECDSA',  'FIPS204', 'FIPS205', 'RSA PSS']
    algorithms = [alg for alg in target_order if alg in df['algorithm'].unique()]
    
    all_stages = df['stage'].unique()
    stages_with_data = []
    for stage in all_stages:
        stage_df = df[df['stage'] == stage]
        has_data = any(not stage_df[stage_df['algorithm'] == alg].empty for alg in algorithms)
        if has_data:
            stages_with_data.append(stage)
    
    if not stages_with_data:
        print("No data found for selected algorithms.")
        return

    print("\n=== Median Execution Times per Stage (ms) ===")
    print(f"{'Algorithm':<15} | {'Stage':<20} | {'Median (ms)'}")
    print("-" * 55)
    stage_medians = {}
    for alg in algorithms:
        alg_stage_medians = {}
        for stage in stages_with_data:
            data_us = df[(df['algorithm'] == alg) & (df['stage'] == stage)]['time_us']
            if not data_us.empty:
                alg_stage_medians[stage] = data_us.median() / 1000
        stage_medians[alg] = alg_stage_medians

        total_ms = sum(alg_stage_medians.values())
        for stage, median_ms in alg_stage_medians.items():
            percent = (median_ms / total_ms * 100) if total_ms > 0 else 0
            print(f"{alg:<15} | {stage:<20} | {median_ms:.2f} ms ({percent:.1f}%)")
    print("-" * 55 + "\n")
    colors = {
        'ECDSA': '#1f77b4',
        'ECDH': '#ff7f0e',
        'FIPS203': '#2ca02c',
        'FIPS204': '#d62728',
        'FIPS205': '#9467bd',
        'RSA PSS': '#8c564b'
    }
    
    if len(stages_with_data) == 1:
        fig, axes = plt.subplots(1, 1, figsize=(10, 10))
        axes = [axes]
    else:
        fig, axes = plt.subplots(1, len(stages_with_data), figsize=(20, 10))
    
    for i, stage in enumerate(stages_with_data):
        stage_df = df[df['stage'] == stage]
        
        plot_data = []
        labels = []
        current_colors = []
        
        for alg in algorithms:
            data = stage_df[stage_df['algorithm'] == alg]['time_us'] / 1000
            if not data.empty:
                plot_data.append(data)
                labels.append(alg)
                current_colors.append(colors.get(alg, '#95a5a6'))
        
        bp = axes[i].boxplot(plot_data, labels=labels, patch_artist=True, 
                             medianprops={'color': 'black', 'linewidth': 1.5})
        
        for patch, color in zip(bp['boxes'], current_colors):
            patch.set_facecolor(color)
            patch.set_alpha(0.7)
        
        axes[i].set_title(f"{stage.replace('_', ' ').title()}")
        axes[i].set_ylabel("Time (ms) [logarithmic scale]", fontweight='bold')
        axes[i].set_yscale('log')
        axes[i].grid(True, which="both", ls="-", alpha=0.2)
        axes[i].tick_params(axis='x', rotation=45)

    plt.tight_layout()
    
    output_path = "statistics/rendered_plots/plot_execution_times.pdf"
    plt.savefig(output_path, format="pdf", bbox_inches='tight')

if __name__ == "__main__":
    df = load_data()
    if df is not None:
        create_refined_time_plot(df)
    else:
        print("No data found.")