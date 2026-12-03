# RunCheck evaluation results

| System | Broken repos verified-running | Unfixable repos stopped correctly | Clean controls verified, no false fixes | Manual steps avoided (fixes in verified runs) | Mean time |
|---|---|---|---|---|---|
| plain | - | - | - | - | - |
| llm_once | - | - | - | - | - |
| runcheck | - | - | - | - | - |
| runcheck+llm | - | - | - | - | - |

## Per case

| System | Case | Expected | Status | Correct | Fixes | Reason |
|---|---|---|---|---|---|---|
| plain | clean_script | fix | VERIFIED | yes | 0 | script check passed |
| llm_once | clean_script | fix | VERIFIED | yes | 0 | script check passed |
| runcheck | clean_script | fix | VERIFIED | yes | 0 | script check passed |
| runcheck+llm | clean_script | fix | VERIFIED | yes | 0 | script check passed |
| plain | uidai | unknown | STOPPED | no | 0 | failed at step 2 (HARDCODED_PATH) |
| llm_once | uidai | unknown | STOPPED | no | 0 | failed at step 2 (HARDCODED_PATH) |
| runcheck | uidai | unknown | STOPPED | no | 0 | code reads /Users/geetanshgoyal/Downloads/uidai/api_data_aadhar_biometric, a path on the author's machine; that data is not in the repo |
| runcheck+llm | uidai | unknown | STOPPED | no | 0 | code reads /Users/geetanshgoyal/Downloads/uidai/api_data_aadhar_biometric, a path on the author's machine; that data is not in the repo |
| plain | django-crm | unknown | VERIFIED | no | 0 | web check passed |
| llm_once | django-crm | unknown | VERIFIED | no | 0 | web check passed |
| runcheck | django-crm | unknown | VERIFIED | no | 0 | web check passed |
| runcheck+llm | django-crm | unknown | VERIFIED | no | 0 | web check passed |
| plain | cyber-incident | unknown | VERIFIED | no | 0 | web check passed |
| llm_once | cyber-incident | unknown | VERIFIED | no | 0 | web check passed |
| runcheck | cyber-incident | unknown | VERIFIED | no | 0 | web check passed |
| runcheck+llm | cyber-incident | unknown | VERIFIED | no | 0 | web check passed |
| plain | Instagram-CLI-python | unknown | STOPPED | no | 0 | failed at check (NEEDS_INPUT) |
| llm_once | Instagram-CLI-python | unknown | STOPPED | no | 0 | failed at check (NEEDS_INPUT) |
| runcheck | Instagram-CLI-python | unknown | STOPPED | no | 0 | the program waits for keyboard input (a login or prompt); RunCheck does not type for you |
| runcheck+llm | Instagram-CLI-python | unknown | STOPPED | no | 0 | the program waits for keyboard input (a login or prompt); RunCheck does not type for you |
| plain | spook | unknown | STOPPED | no | 0 | failed at check (MISSING_MODULE) |
| llm_once | spook | unknown | STOPPED | no | 0 | failed at check (MISSING_MODULE) |
| runcheck | spook | unknown | STOPPED | no | 0 | requires a secret (DefaultCredentialsError); not attempted - RunCheck never asks for or stores keys |
| runcheck+llm | spook | unknown | STOPPED | no | 0 | requires a secret (DefaultCredentialsError); not attempted - RunCheck never asks for or stores keys |
