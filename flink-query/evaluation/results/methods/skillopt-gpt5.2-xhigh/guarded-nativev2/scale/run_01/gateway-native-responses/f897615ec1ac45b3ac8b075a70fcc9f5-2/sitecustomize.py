import benchflow_litellm_bedrock_patch

# Reviewed native Responses bootstrap after original native Bedrock patch.
try:
 import sys as _s
 _s.dont_write_bytecode=True
 import hashlib as _h
 from pathlib import Path as _P
 _r=_P(__file__).parent
 _checks={'_skillopt_responses_capture.py': '6cf23222566ea1d6c869d99f984c93d01950f9ba88a5a3e0a01a5273fcbd7532', '_skillopt_responses_post.py': '72b51d77c5d9d69364f950f4f7c71663410e46f3993a6f28680781b74c276d85', '_skillopt_responses_plane.py': 'd2b775d972bc7f578da4c6b1ab35d4a13078584d85266d4d45d4b555d45c4b19', '_skillopt_responses_parent.py': '8651a3f64d1cc4f1ee64936dd3f8cd2b1ac08dcd9d4c77a329ee9e99092de731', '_skillopt_responses_bootstrap.py': 'ff9d888e68e8175490090fe8102d7b6b84fbfa26634d3453ceed257a2b20b687', 'RESPONSES_BOOTSTRAP_PLAN.json': '95e6844db3811bd8b3c204b6cc9c7f18081028d10294fdb15411731c6c100203', 'benchflow_litellm_callback.py': 'c46d2c842e664146910a931203eb1b8ed105411213ac26efdadca328d9c54115'}
 for _n,_v in _checks.items():
  if (_r/_n).is_symlink() or _h.sha256((_r/_n).read_bytes()).hexdigest()!=_v: raise RuntimeError('bootstrap_source_hash_mismatch')
 import _skillopt_responses_bootstrap
except BaseException as _e:
 import os as _o
 _s.stderr.write('NativeResponsesBootstrapError:'+type(_e).__name__+'\n');_s.stderr.flush();_o._exit(78)
