-- Bronze: the file exactly as CMS published it. No casting, no renaming, no
-- opinions. If a number here disagrees with CMS, the bug is downstream.
select *
from read_csv_auto(
    '{{ var("raw_dir") }}/DE1_0_2009_Beneficiary_Summary_File_Sample_1.csv',
    header = true,
    all_varchar = true
)
