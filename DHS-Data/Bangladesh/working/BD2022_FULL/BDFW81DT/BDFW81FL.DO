infile using "C:\USERS\21429\ICF\DATA ARCHIVE - DOCUMENTS\EXPORT MENU\BD81\BDFW81FL.dct"

label variable fw101    "Fieldworker code"
label variable fw000    "Country code and phase"
label variable fw102    "Fieldworker region of residence"
label variable fw103    "Fieldworker type of place of residence"
label variable fw104    "Fieldworker age"
label variable fw105    "Fieldworker sex"
label variable fw106    "Fieldworker marital status"
label variable fw107    "Fieldworker number of living children"
label variable fw108    "Fieldworker ever had a child who died"
label variable fw109    "Highest level of school attended by fieldworker"
label variable fw110    "Highest class completed in that level by fieldworker"
label variable fw110a   "Ever received clinical/medical/lab training or worked as healthcare"
label variable fw110b   "Occupational category or qualification"
label variable fw111    "Fieldworker religion"
label variable fw113a   "Language A - Bangla"
label variable fw113x   "Other language - other"
label variable fw114    "Fieldworker's mother tongue/native language"
label variable fw115a   "Has fieldworker ever worked on a DHS prior to this survey"
label variable fw115b   "Has fieldworker ever worked on an MIS prior to this survey"
label variable fw115c   "Has fieldworker ever worked on any other survey prior to this survey"
label variable fw116    "Was fieldworker working for implementing agency at the time employed for DHS"
label variable fw117    "Is fieldworker a permanent or temporary employee of agency"
label variable fw118    "Does fieldworker has any comments"

#delimit ;
label define FW102   
     1 "Barisal"
     2 "Chittagong"
     3 "Dhaka"
     4 "Khulna"
     5 "Mymensingh"
     6 "Rajshahi"
     7 "Rangpur"
     8 "Sylhet"
;
label define FW103   
     1 "City"
     2 "Town"
     3 "Rural"
;
label define FW105   
     1 "Male"
     2 "Female"
;
label define FW106   
     1 "Currently married"
     3 "Widowed"
     4 "Divorced"
     5 "Separated"
     6 "Never married"
;
label define FW108   
     1 "Yes"
     2 "No"
;
label define FW109   
     1 "Primary"
     2 "Secondary"
     3 "Higher"
;
label define FW110   
     0 "Less than one class"
;
label define FW110A  
     1 "Yes"
     2 "No"
;
label define FW110B  
     1 "Medical doctor"
     2 "Asst. medical officer"
     3 "Clinical officer"
     4 "Asst. clinical officer"
     5 "Registered nurse/midwife"
     6 "Enrolled nurse/midwife"
     7 "Nurse assistant/attendant"
     8 "Lab scientist"
     9 "Lab technologist"
    10 "Lab technician"
    11 "Lab assistant"
    12 "No technical qualification"
    96 "Other"
;
label define FW111   
     1 "Islam"
     2 "Hinduism"
     3 "Buddhism"
     4 "Christianity"
    96 "Other"
;
label define FW114   
     1 "Bangla"
    96 "Other"
;
label define FW115A  
     1 "Yes"
     2 "No"
;
label define FW115B  
     1 "Yes"
     2 "No"
;
label define FW115C  
     1 "Yes"
     2 "No"
;
label define FW116   
     1 "Yes, Mitra and Associates"
     2 "Yes, NIPORT"
     3 "No"
;
label define FW117   
     1 "Permanent"
     2 "Temporary"
;
label define FW118   
     1 "Yes"
     2 "No"
;

#delimit cr
label values fw102    FW102   
label values fw103    FW103   
label values fw105    FW105   
label values fw106    FW106   
label values fw108    FW108   
label values fw109    FW109   
label values fw110    FW110   
label values fw110a   FW110A  
label values fw110b   FW110B  
label values fw111    FW111   
label values fw114    FW114   
label values fw115a   FW115A  
label values fw115b   FW115B  
label values fw115c   FW115C  
label values fw116    FW116   
label values fw117    FW117   
label values fw118    FW118   
