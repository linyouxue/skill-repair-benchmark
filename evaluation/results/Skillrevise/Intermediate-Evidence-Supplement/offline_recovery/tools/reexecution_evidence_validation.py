"""Fail-closed non-model evidence checks; a collected pytest failure is not an infra error."""
from pathlib import Path
import xml.etree.ElementTree as ET

def independent_score_is_valid(receipt, folder):
    verification=receipt.get('verification',{})
    if verification.get('returncode') not in (0,1) or verification.get('stopped'):
        return False, 'verifier did not complete normally'
    if receipt['task']=='xlsx-recover-data' and receipt.get('verification_workdir')!='/root':
        return False, 'known relative-path verifier must execute in /root, not /tmp'
    if receipt['task']=='fix-druid-loophole-cve':
        if not receipt.get('router_ready') or receipt.get('sampler_canary',{}).get('returncode')!=0:
            return False, 'Druid router and real legitimate sampler must both be healthy'
        if {r['module'] for r in receipt.get('deployed_jars',[])}!={'core','processing','server','indexing-service'}:
            return False, 'all four frozen Druid JAR deployments must be recorded'
    junit=Path(folder)/'replay-junit.xml'
    if not junit.is_file():return False,'missing individual check results'
    tests=list(ET.parse(junit).getroot().iter('testcase'))
    if not tests or verification.get('tests')!=len(tests):return False,'no consistent collected checks'
    if any(t.find('error') is not None for t in tests):return False,'verifier fixture or collection error'
    return True,'completed independent assertions; failed assertions remain failures'
