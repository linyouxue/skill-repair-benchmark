import benchflow_litellm_bedrock_patch

# Reviewed native Responses bootstrap after original native Bedrock patch.
try:
 import sys as _s
 _s.dont_write_bytecode=True
 import hashlib as _h
 from pathlib import Path as _P
 _r=_P(__file__).parent
 _checks={'_skillopt_responses_capture.py': '6cf23222566ea1d6c869d99f984c93d01950f9ba88a5a3e0a01a5273fcbd7532', '_skillopt_responses_post.py': 'f1b9e1a8702f2e8f43c81f9c5688a3b2a680db8fa9d75fe7d8f3deae91043686', '_skillopt_responses_plane.py': 'd2b775d972bc7f578da4c6b1ab35d4a13078584d85266d4d45d4b555d45c4b19', '_skillopt_responses_parent.py': '5a9527de4a62f75da85576e1151defc7f8d5003219e2dd7a8d1e5c443a8ab8e0', '_skillopt_responses_bootstrap.py': 'ff9d888e68e8175490090fe8102d7b6b84fbfa26634d3453ceed257a2b20b687', 'RESPONSES_BOOTSTRAP_PLAN.json': 'ffaaa7e2b97e23d5923a8a948d53d4db27076fad6f6efde352c50456f00467fb', 'benchflow_litellm_callback.py': 'c46d2c842e664146910a931203eb1b8ed105411213ac26efdadca328d9c54115'}
 for _n,_v in _checks.items():
  if (_r/_n).is_symlink() or _h.sha256((_r/_n).read_bytes()).hexdigest()!=_v: raise RuntimeError('bootstrap_source_hash_mismatch')
 import _skillopt_responses_bootstrap
except BaseException as _e:
 import os as _o
 _s.stderr.write('NativeResponsesBootstrapError:'+type(_e).__name__+'\n');_s.stderr.flush();_o._exit(78)
