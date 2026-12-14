import json, os, shutil

OUT = '../build-firefox'
FILES = ['background.js', 'content-ai.js', 'content-site.js']

shutil.rmtree(OUT, ignore_errors=True)
os.makedirs(OUT)
for f in FILES:
    shutil.copy(f, OUT)

m = json.load(open('manifest.json'))
m['background'] = {'scripts': ['background.js']}
m['browser_specific_settings'] = {
    'gecko': {
        'id': 'promptcraft@getpromptcraft.org',
        'strict_min_version': '128.0',
        'data_collection_permissions': {
            'required': ['authenticationInfo', 'websiteContent']
        }
    }
}
json.dump(m, open(OUT + '/manifest.json', 'w'), indent=2, ensure_ascii=False)
print('✅ build-firefox régénéré')
