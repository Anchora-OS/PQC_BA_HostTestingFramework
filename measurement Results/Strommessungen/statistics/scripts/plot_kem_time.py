import pandas as pd
import matplotlib.pyplot as plt
import glob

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
    for file in csv_files:
        try:
            df = pd.read_csv(file)
            if all(col in df.columns for col in ['algorithm', 'stage', 'time_us']):
                all_data.append(df[['algorithm', 'stage', 'time_us']])
        except Exception as e:
            print(f"Error reading {file}: {e}")
    
    if not all_data:
        return None
    df = pd.concat(all_data, ignore_index=True)
    return df

def create_logical_phase_plot(df):
    logical_phases = [
        {
            "title": "Key Generation",
            "short_name": "Key Generation",
            "ECDH_keyword": "keypair",
            "FIPS203_keyword": "keypair"
        },
        {
            "title": "Encapsulation\n(ECDH: Key Exchange)",
            "short_name": "Encapsulation",
            "ECDH_keyword": "key exchange",
            "FIPS203_keyword": "encapsulation"
        },
        {
            "title": "Decapsulation\n(ECDH: Compute Secret)",
            "short_name": "Decapsulation",
            "ECDH_keyword": "shared secret",
            "FIPS203_keyword": "shared secret" 
        }
    ]
    
    print("\n=== Median Execution Times per KEM Phase (ms) ===")
    print(f"{'Algorithm':<15} | {'Phase':<25} | {'Median (ms)'}")
    print("-" * 60)
    
    for phase in logical_phases:
        ecdh_mask = (df['algorithm'] == 'ECDH') & (df['stage'].str.contains(phase['ECDH_keyword'], case=False, na=False))
        ecdh_data = df[ecdh_mask]['time_us'] / 1000
        if not ecdh_data.empty:
            print(f"{'ECDH':<15} | {phase['short_name']:<25} | {ecdh_data.median():.2f}")
            
        fips_mask = (df['algorithm'] == 'FIPS203') & (df['stage'].str.contains(phase['FIPS203_keyword'], case=False, na=False))
        fips_data = df[fips_mask]['time_us'] / 1000
        if not fips_data.empty:
            print(f"{'FIPS203':<15} | {phase['short_name']:<25} | {fips_data.median():.2f}")
            
    print("-" * 60 + "\n")

    colors = {
        'ECDH': '#ff7f0e',
        'FIPS203': '#2ca02c'
    }
    
    fig, axes = plt.subplots(1, 3, figsize=(18, 8))
    
    for i, phase in enumerate(logical_phases):
        plot_data = []
        labels = []
        current_colors = []
        
        ecdh_mask = (df['algorithm'] == 'ECDH') & (df['stage'].str.contains(phase['ECDH_keyword'], case=False, na=False))
        ecdh_data = df[ecdh_mask]['time_us'] / 1000
        if not ecdh_data.empty:
            plot_data.append(ecdh_data)
            labels.append('ECDH')
            current_colors.append(colors['ECDH'])
            
        fips_mask = (df['algorithm'] == 'FIPS203') & (df['stage'].str.contains(phase['FIPS203_keyword'], case=False, na=False))
        fips_data = df[fips_mask]['time_us'] / 1000
        if not fips_data.empty:
            plot_data.append(fips_data)
            labels.append('FIPS203')
            current_colors.append(colors['FIPS203'])
            
        if plot_data:
            bp = axes[i].boxplot(plot_data, labels=labels, patch_artist=True, 
                                 widths=0.3, medianprops={'color': 'black', 'linewidth': 1.5})
            
            for patch, color in zip(bp['boxes'], current_colors):
                patch.set_facecolor(color)
                patch.set_alpha(0.7)
                
        axes[i].set_title(phase['title'], pad=15)
        axes[i].set_ylabel("Execution Time (ms) [logarithmic scale]", fontweight='bold', fontsize=16)
        axes[i].set_yscale('log')
        axes[i].grid(True, which="both", ls="-", alpha=0.2)
        axes[i].tick_params(axis='x', labelsize=16)
        axes[i].tick_params(axis='y', labelsize=16)

    plt.tight_layout()
    
    output_path = "statistics/rendered_plots/plot_kem_vs_ecdh_phases.pdf"
    plt.savefig(output_path, format="pdf", bbox_inches='tight')

if __name__ == "__main__":
    df = load_data()
    if df is not None:
        create_logical_phase_plot(df)
    else:
        print("No data found.")