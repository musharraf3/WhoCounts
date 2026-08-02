select *
from read_csv_auto(
    '{{ var("raw_dir") }}/DE1_0_2008_to_2010_Outpatient_Claims_Sample_1.csv',
    header = true,
    all_varchar = true
)
