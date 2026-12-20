"""Import-only payload for a future approved isolated AMD64 tool interpreter.

Default is dry. Explicit mode is meant only inside the no-key install container;
no Conversation/Agent instance, CLI main/ACP, model call or subprocess runs.
"""
import argparse
import importlib.metadata
import json,os,platform,re,runpy,socket,subprocess,sys

def main():
 p=argparse.ArgumentParser();p.add_argument('--approved-in-container-only',action='store_true');a=p.parse_args()
 if not a.approved_in_container_only:print(json.dumps({'dry_run':True,'imports_performed':False,'model_calls':0}));return
 assert sys.platform=='linux' and platform.machine()=='x86_64' and sys.version_info[:2]==(3,12)
 assert sys.executable=='/root/.local/share/uv/tools/openhands/bin/python'
 os.environ['LITELLM_LOCAL_MODEL_COST_MAP']='True';os.environ['PYTHON_DOTENV_DISABLED']='1'
 os.environ['OPENHANDS_SUPPRESS_BANNER']='1'
 attempts={'network':0,'subprocess':0}
 def no_network(*a,**k):attempts['network']+=1;raise RuntimeError('Network forbidden in import-only probe')
 def no_process(*a,**k):attempts['subprocess']+=1;raise RuntimeError('Subprocess forbidden in import-only probe')
 # Keep the real class interface, including Popen[bytes] used in dependency
 # annotations. Intercept construction before the native initializer can fork.
 class GuardedPopen(subprocess.Popen):
  def __init__(self,*a,**k):no_process(*a,**k)
 socket.socket.connect=no_network;socket.socket.connect_ex=no_network;socket.create_connection=no_network;socket.getaddrinfo=no_network;subprocess.Popen=GuardedPopen
 import openhands_cli.entrypoint
 from openhands_cli.acp_impl.agent import base_agent,local_agent
 from openhands.sdk import Agent,Conversation
 from openhands.sdk.context import AgentContext
 assert callable(openhands_cli.entrypoint.main) and callable(Agent) and callable(Conversation) and callable(AgentContext)
 namespace=runpy.run_path('/opt/benchflow/bin/openhands-benchmark-executor',run_name='skillopt_import_only')
 namespace['install_adapter']({'BENCHMARK_EXECUTOR_MAX_ITERATIONS':'60','BENCHFLOW_OPENHANDS_DISABLE_SUBAGENTS':'0'}) # In-memory definitions only, never CLI main/ACP/prompt.
 pairs=[[d.metadata['Name'],d.version] for d in importlib.metadata.distributions()]
 assert attempts=={'network':0,'subprocess':0}
 print(json.dumps({'passed':True,'machine':platform.machine(),'platform':sys.platform,'python':list(sys.version_info[:3]),'executable':sys.executable,'distributions':pairs,'entrypoint_imported':True,'adapter_hooks_imported':True,'no_agent_or_conversation_instance_created':True,'network_attempts':attempts['network'],'subprocess_attempts':attempts['subprocess'],'model_calls':0}))
if __name__=='__main__':main()
