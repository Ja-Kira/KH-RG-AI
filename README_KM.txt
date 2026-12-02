សម្រាយរឿង (SAMRAY REUNG) — NEXUS STUDIO v31 (NEW STYLE, COLORS & BUTTON UX/UI)
================================================================================

អ្វីដែលបានផ្លាស់ប្ដូរថ្មីទាំងស្រុងនៅក្នុង v31:
1. រចនាបថ និងរូបភាព Logo/Background ថ្មីទាំងអស់ (Cyber-Emerald & Royal Indigo):
   - ប្ដូររូបភាព Logo ថ្មី (Hexagon Cinema AI Equalizer) និង Background Studio ថ្មី។
2. ប្រព័ន្ធប្ដូរពណ៌ (4 Live Theme Color Palettes) នៅរបារខាងលើ៖
   - 💎 Cyber Emerald (បៃតងត្បូងមរកត & ខៀវទឹកសមុទ្រ)
   - 🌌 Royal Sapphire (ខៀវត្បូងកណ្ដៀង & ស្វាយ)
   - 🔥 Crimson Neon (ក្រហមឈូក Neon & ទឹកក្រូច)
   - 👑 Angkor Gold (មាសប្រណិត & ស្វាយចាស់)
3. ប៊ូតុង StudioButton រចនាថ្មីគ្រប់កន្លែង (Rounded Pill & 3D Glass Rim):
   - រាល់ប៊ូតុងទាំងអស់ក្នុងកម្មវិធីត្រូវបានបង្កើតថ្មីដោយ Canvas Rounded Corners មានស៊ុមភ្លឺ ពន្លឺ 3D ខាងលើ ព្រមទាំង Hover, Press និង Active Glow States គ្រប់ប៊ូតុង!


ប្រព័ន្ធលក់ License Key (ត្រូវ Deploy server មុនចេញឃីឱ្យអតិថិជន)
-----------------------------------------------------------------
ប្រព័ន្ធនេះប្រើ License API server និង PostgreSQL។ ឃីចាប់ផ្ដើមរាប់ថ្ងៃនៅពេល Activate លើកដំបូង, អនុញ្ញាត ១ ម៉ាស៊ីនក្នុងមួយឃី, ហើយគាំទ្រ 7/15/30 ថ្ងៃ។ កម្មវិធីត្រូវភ្ជាប់អ៊ីនធឺណិតដើម្បីផ្ទៀងផ្ទាត់; មិនមាន offline grace period ទេ។

ជម្រើស Hosting ឥតគិតថ្លៃសម្រាប់សាកល្បង:
- Render Free Web Service សម្រាប់ API + Neon Free សម្រាប់ PostgreSQL គឺសមស្របសម្រាប់ prototype។ Render Free Web Service ដេកបន្ទាប់ពីគ្មាន request 15 នាទី ហើយអាចចំណាយប្រហែល 1 នាទីដើម្បីភ្ញាក់ឡើងវិញ។ ដូច្នេះកម្មវិធីអាចបើកយឺត ឬត្រូវសាកម្តងទៀត។
- កុំប្រើ Render Free PostgreSQL សម្រាប់ទិន្នន័យ License ពិត ព្រោះគេកំណត់ឱ្យផុតកំណត់ 30 ថ្ងៃ។ Neon Free ជា plan ឥតគិតថ្លៃបន្ត ប៉ុន្តែមាន quota/កម្រិតប្រើប្រាស់ ហើយ compute ដេកពេលអសកម្ម។
- Free hosting មិនសមស្របសម្រាប់ការលក់ដែលត្រូវការសេវាមិនដាច់។ ពេលមានអតិថិជន គួរប្ដូរ Web Service និង Database ទៅ plan មានថ្លៃ និងធ្វើ backup ជាប្រចាំ។ ថ្លៃ Gemini API នៅតែជាការចំណាយផ្សេងពី hosting។

សុវត្ថិភាពសំខាន់៖
- ដាក់ GEMINI_API_KEY និង ADMIN_TOKEN ក្នុង Environment Variables របស់ server ប៉ុណ្ណោះ។ កុំដាក់ក្នុង `.exe`, `license_config.json`, GitHub ឬឯកសារដែលផ្ញើឱ្យអតិថិជន។
- `build_windows.bat` មិនចម្លង `.env` ទៅ `dist` ទៀតទេ។ អតិថិជនទទួល `SamrayReung.exe` និង `license_config.json` ប៉ុណ្ណោះ ព្រមទាំងដំឡើង FFmpeg ផ្ទាល់ខ្លួន។
- Gemini API request ត្រូវឆ្លងកាត់ server; quota រាប់ចំនួន request ប្រចាំខែតាមឃី។ កម្មវិធីបែង audio ជា chunk រហូតដល់ 4 នាទី ដូច្នេះ request មួយអាចមាន audio ដល់ 4 នាទី។ ការបញ្ចេញឃីត្រូវកំណត់ quota ដែលសមស្របនឹងថ្លៃ API របស់អ្នក។
- កម្មវិធីប្រើ SHA-256 hash នៃ Windows MachineGuid សម្រាប់ចាក់សោម៉ាស៊ីន (មិនផ្ញើតម្លៃ MachineGuid ដើម) ហើយរក្សា License Key ក្នុង AppData របស់ Windows។
- ឃីត្រូវរក្សាទុកដោយអ្នកលក់ និងបង្ហាញតែម្តងនៅពេលបង្កើត។ ប្រព័ន្ធនេះមិនទាន់ភ្ជាប់ payment gateway ទេ; អ្នកទទួលប្រាក់ហើយចេញឃីដោយដៃ។

ដាក់ Server ឥតគិតថ្លៃសម្រាប់សាកល្បង (Render + Neon):
1. រក្សាទុក source code ក្នុង private Git repository; ពិនិត្យឱ្យប្រាកដថា `.env` មិនត្រូវបាន upload។
2. បង្កើត PostgreSQL project លើ Neon ហើយចម្លង connection string។
3. លើ Render បង្កើត Web Service ពី repository នោះ។ ជ្រើស Free, Dockerfile `license_server/Dockerfile`, build context ជា repository root, Health Check Path `/health`។
4. ដាក់ Environment Variables លើ Render៖ `DATABASE_URL` (Neon connection string), `GEMINI_API_KEY` (API key របស់អ្នក) និង `ADMIN_TOKEN` (សម្ងាត់វែង/random)។ ប្រើ connection string ដែលបើក SSL និងកុំដាក់ secrets ក្នុង Git។
5. ពេល Deploy រួច កែ `api_base_url` ក្នុង `license_config.json` ទៅ URL Render ពិត រួចរត់ `build_windows.bat` ម្ដងទៀត។
6. បង្កើត token ចៃដន្យដោយ `py -c "import secrets; print(secrets.token_urlsafe(32))"`។ ដាក់តម្លៃដូចគ្នាជា `ADMIN_TOKEN` ក្នុង Render និង `SAMRAY_LICENSE_ADMIN_TOKEN` ក្នុង PowerShell អ្នកលក់។ កំណត់ URL អ្នកលក់ដោយ `$env:SAMRAY_LICENSE_SERVER_URL="https://your-service.onrender.com"`។ កុំចែករំលែក token នេះ។
7. ចេញឃីដោយប្រើ `py license_server\manage.py create --days 7 --monthly-requests 60`។ ប្ដូរ `--days` ទៅ 15 ឬ 30 តាមគម្រោង។ `monthly-requests` ត្រូវជ្រើសដោយអ្នកលក់ ដើម្បីកំណត់ចំនួន Gemini request ក្នុងមួយខែ។ ឃី 60 requests អនុញ្ញាត audio ដល់ប្រហែល 240 នាទីក្នុងខែ (request មួយអាចមាន chunk ដល់ 4 នាទី; chunk ខ្លីក៏រាប់ជា 1 request)។
8. អតិថិជនបើក `.exe`, បញ្ចូលឃីម្តង; កម្មវិធីរក្សាទុកឃីក្នុង AppData ហើយផ្ទៀងផ្ទាត់ server រាល់ពេលបើកកម្មវិធី។

គ្រប់គ្រងឃី៖
- បិទឃី៖ `py license_server\manage.py revoke SR-XXXX-XXXX-XXXX-XXXX-XXXX-XXXX-XXXX-XXXX`
- អនុញ្ញាតឱ្យអតិថិជនផ្ទេរទៅម៉ាស៊ីនថ្មី៖ `py license_server\manage.py reset-device SR-XXXX-XXXX-XXXX-XXXX-XXXX-XXXX-XXXX-XXXX`
- សាកល្បង server ក្នុង local environment៖ `py -m venv .venv-license`, រួចប្រើ `.\.venv-license\Scripts\python.exe -m pip install -r license_server\requirements.txt` និង `.\.venv-license\Scripts\python.exe -m uvicorn license_server.app:app --reload`។ សម្រាប់ production ត្រូវប្រើ PostgreSQL និង HTTPS; SQLite មិនសមស្របសម្រាប់ server ដែលដាក់លក់។
