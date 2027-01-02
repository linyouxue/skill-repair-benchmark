import os,sys,json,shutil,tempfile,hashlib
from pathlib import Path
src=next((Path(__file__).resolve().parents[1]/'runs/flink-query/scale/run_01_attempt_04/gateway-native-responses').glob('*-2'))
os.environ['LITELLM_LOCAL_MODEL_COST_MAP']='True'
for name in 'HTTP_PROXY HTTPS_PROXY http_proxy https_proxy'.split():os.environ[name]='http://127.0.0.1:64459'
with tempfile.TemporaryDirectory() as tmp:
    d=Path(tmp)
    for f in src.glob('*.py'):
        if f.name!='sitecustomize.py':shutil.copy(f,d)
    sys.path.insert(0,tmp)
    import _skillopt_responses_parent as p
    config=dict(model_list=[dict(model_name=name,litellm_params=dict(api_base=p.BASE,timeout=3600,model='openai/gpt-5.2',extra_headers={'Connection':'close'})) for name in sorted(p.ALL_ALIASES)],
        router_settings=dict(num_retries=0,disable_cooldowns=True),litellm_settings=dict(callbacks=[p.CALLBACK_REF]))
    (d/'config.yaml').write_bytes(p.encoded(config))
    files={f.name:p.digest(f.read_bytes()) for f in d.glob('_skillopt*.py')}
    plan=dict(files_sha256=files,expected_proxy=os.environ['HTTP_PROXY'],public_config_projection=p.public_config_projection(config),private_capture_root=str(d/'.local'),callback_source_sha256=p.digest((d/(p.CALLBACK_MODULE+'.py')).read_bytes()),config_sha256=p.digest((d/'config.yaml').read_bytes()))
    path=d/'plan.json'
    path.write_bytes(p.encoded(plan))
    assert 'SSL_CERT_FILE' in os.environ
    try:p.activate_child(path)
    except p.RuntimeInjectionError as e:
        print('inherited',str(e))
        assert str(e)=='TLS_override_forbidden'
    else: raise RuntimeError('missing reproduction')
    del os.environ['SSL_CERT_FILE']
    assert p.activate_child(path)['resolver_pairs']
    print('default verified TLS, resolver bootstrap passed, no model call')
