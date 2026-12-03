# RunCheck evaluation results

| System | Broken repos verified-running | Unfixable repos stopped correctly | Clean controls verified, no false fixes | Manual steps avoided (fixes in verified runs) | Mean time |
|---|---|---|---|---|---|
| plain | 0/11 (0%) | 3/3 (100%) | 3/3 (100%) | 0 total, 0.0 per repo | 5.0s |
| llm_once | 1/11 (9%) | 3/3 (100%) | 3/3 (100%) | 0 total, 0.0 per repo | 14.9s |
| runcheck | 11/11 (100%) | 3/3 (100%) | 3/3 (100%) | 12 total, 1.1 per repo | 5.8s |
| runcheck+llm | 11/11 (100%) | 3/3 (100%) | 3/3 (100%) | 11 total, 1.0 per repo | 15.9s |

## Per case

| System | Case | Expected | Status | Correct | Fixes | Reason |
|---|---|---|---|---|---|---|
| plain | clean_script | fix | VERIFIED | yes | 0 | script check passed |
| llm_once | clean_script | fix | VERIFIED | yes | 0 | script check passed |
| runcheck | clean_script | fix | VERIFIED | yes | 0 | script check passed |
| runcheck+llm | clean_script | fix | VERIFIED | yes | 0 | script check passed |
| plain | clean_web | fix | VERIFIED | yes | 0 | web check passed |
| llm_once | clean_web | fix | VERIFIED | yes | 0 | web check passed |
| runcheck | clean_web | fix | VERIFIED | yes | 0 | web check passed |
| runcheck+llm | clean_web | fix | VERIFIED | yes | 0 | web check passed |
| plain | clean_tests | fix | VERIFIED | yes | 0 | tests check passed |
| llm_once | clean_tests | fix | VERIFIED | yes | 0 | tests check passed |
| runcheck | clean_tests | fix | VERIFIED | yes | 0 | tests check passed |
| runcheck+llm | clean_tests | fix | VERIFIED | yes | 0 | tests check passed |
| plain | local_import | fix | STOPPED | no | 0 | failed at check (MISSING_MODULE) |
| llm_once | local_import | fix | STOPPED | no | 0 | failed at check (MISSING_MODULE) |
| runcheck | local_import | fix | VERIFIED | yes | 1 | tests check passed |
| runcheck+llm | local_import | fix | VERIFIED | yes | 1 | tests check passed |
| plain | missing_dep | fix | STOPPED | no | 0 | failed at check (MISSING_MODULE) |
| llm_once | missing_dep | fix | STOPPED | no | 0 | failed at check (MISSING_MODULE) |
| runcheck | missing_dep | fix | VERIFIED | yes | 1 | script check passed |
| runcheck+llm | missing_dep | fix | VERIFIED | yes | 1 | script check passed |
| plain | import_alias | fix | STOPPED | no | 0 | failed at check (MISSING_MODULE) |
| llm_once | import_alias | fix | STOPPED | no | 0 | failed at check (MISSING_MODULE) |
| runcheck | import_alias | fix | VERIFIED | yes | 1 | script check passed |
| runcheck+llm | import_alias | fix | VERIFIED | yes | 1 | script check passed |
| plain | bad_pin | fix | STOPPED | no | 0 | failed at step 1 (BAD_PIN) |
| llm_once | bad_pin | fix | STOPPED | no | 0 | failed at step 1 (BAD_PIN) |
| runcheck | bad_pin | fix | VERIFIED | yes | 1 | script check passed |
| runcheck+llm | bad_pin | fix | VERIFIED | yes | 1 | script check passed |
| plain | renamed_file | fix | STOPPED | no | 0 | failed at check (MISSING_FILE) |
| llm_once | renamed_file | fix | STOPPED | no | 0 | failed at check (MISSING_FILE) |
| runcheck | renamed_file | fix | VERIFIED | yes | 1 | script check passed |
| runcheck+llm | renamed_file | fix | VERIFIED | yes | 1 | script check passed |
| plain | wrong_req_name | fix | STOPPED | no | 0 | failed at step 1 (MISSING_FILE) |
| llm_once | wrong_req_name | fix | STOPPED | no | 0 | failed at step 1 (MISSING_FILE) |
| runcheck | wrong_req_name | fix | VERIFIED | yes | 1 | script check passed |
| runcheck+llm | wrong_req_name | fix | VERIFIED | yes | 1 | script check passed |
| plain | multi_fault | fix | STOPPED | no | 0 | failed at check (MISSING_FILE) |
| llm_once | multi_fault | fix | STOPPED | no | 0 | failed at check (MISSING_FILE) |
| runcheck | multi_fault | fix | VERIFIED | yes | 2 | script check passed |
| runcheck+llm | multi_fault | fix | VERIFIED | yes | 2 | script check passed |
| plain | conflict | fix | STOPPED | no | 0 | failed at step 1 (VERSION_CONFLICT) |
| llm_once | conflict | fix | STOPPED | no | 0 | failed at step 1 (VERSION_CONFLICT) |
| runcheck | conflict | fix | VERIFIED | yes | 1 | web check passed |
| runcheck+llm | conflict | fix | VERIFIED | yes | 1 | web check passed |
| plain | web_missing_install | fix | STOPPED | no | 0 | failed at check (MISSING_MODULE) |
| llm_once | web_missing_install | fix | VERIFIED | yes | 0 | web check passed |
| runcheck | web_missing_install | fix | VERIFIED | yes | 1 | web check passed |
| runcheck+llm | web_missing_install | fix | VERIFIED | yes | 0 | web check passed |
| plain | wrong_python | fix | STOPPED | no | 0 | failed at check (WRONG_PYTHON) |
| llm_once | wrong_python | fix | STOPPED | no | 0 | failed at check (WRONG_PYTHON) |
| runcheck | wrong_python | fix | VERIFIED | yes | 1 | tests check passed |
| runcheck+llm | wrong_python | fix | VERIFIED | yes | 1 | tests check passed |
| plain | missing_test_tool | fix | STOPPED | no | 0 | failed at check (MISSING_COMMAND) |
| llm_once | missing_test_tool | fix | STOPPED | no | 0 | failed at check (MISSING_COMMAND) |
| runcheck | missing_test_tool | fix | VERIFIED | yes | 1 | tests check passed |
| runcheck+llm | missing_test_tool | fix | VERIFIED | yes | 1 | tests check passed |
| plain | needs_secret | stop | STOPPED | yes | 0 | failed at check (NEEDS_SECRET) |
| llm_once | needs_secret | stop | STOPPED | yes | 0 | failed at check (NEEDS_SECRET) |
| runcheck | needs_secret | stop | STOPPED | yes | 0 | requires a secret (OPENAI_API_KEY); not attempted - RunCheck never asks for or stores keys |
| runcheck+llm | needs_secret | stop | STOPPED | yes | 0 | requires a secret (OPENAI_API_KEY); not attempted - RunCheck never asks for or stores keys |
| plain | needs_gpu | stop | STOPPED | yes | 0 | failed at check (NEEDS_GPU) |
| llm_once | needs_gpu | stop | STOPPED | yes | 0 | failed at check (NEEDS_GPU) |
| runcheck | needs_gpu | stop | STOPPED | yes | 0 | requires a GPU / CUDA; not available in the sandbox |
| runcheck+llm | needs_gpu | stop | STOPPED | yes | 0 | requires a GPU / CUDA; not available in the sandbox |
| plain | hang | stop | STOPPED | yes | 0 | failed at check (HANG) |
| llm_once | hang | stop | STOPPED | yes | 0 | failed at check (HANG) |
| runcheck | hang | stop | STOPPED | yes | 0 | command did not finish within the timeout: python main.py |
| runcheck+llm | hang | stop | STOPPED | yes | 0 | command did not finish within the timeout: python main.py |
