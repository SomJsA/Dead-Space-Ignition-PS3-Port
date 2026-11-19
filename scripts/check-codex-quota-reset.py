"""Use documented app-server account RPC; redeem at most one reset below 2%."""
import argparse
import datetime
import hashlib
import json
from pathlib import Path
import queue
import shutil
import subprocess
import threading
import time
import uuid

ROOT=Path(__file__).resolve().parents[1]
POLICY=ROOT/'artifacts/performance-research/quota-reset-policy-20261113.json'
ATTEMPT=ROOT/'artifacts/performance-research/quota-reset-attempt-20261113.json'


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--out',type=Path,required=True)
    parser.add_argument('--consume-if-below-two',action='store_true')
    parser.add_argument('--credit-id',help='Opaque credit ID from the live main-host usage tool; never an authentication token')
    args=parser.parse_args()
    if args.out.exists():raise ValueError('Existing quota evidence is preserved')
    executable=shutil.which('codex.exe')
    if not executable:raise ValueError('Installed Codex executable unavailable')
    messages=queue.Queue()
    process=subprocess.Popen([executable,'app-server','--listen','stdio://'],stdin=subprocess.PIPE,
        stdout=subprocess.PIPE,stderr=subprocess.DEVNULL,creationflags=subprocess.CREATE_NO_WINDOW)
    def reader():
        for line in process.stdout:
            try:messages.put(json.loads(line))
            except (ValueError,UnicodeError):continue
    threading.Thread(target=reader,daemon=True).start()
    def send(value):process.stdin.write((json.dumps(value)+'\n').encode());process.stdin.flush()
    def rpc(number,method,params=None):
        request=dict(id=number,method=method)
        if params is not None:request['params']=params
        send(request);deadline=time.monotonic()+40
        while time.monotonic()<deadline:
            try:message=messages.get(timeout=min(1,max(.01,deadline-time.monotonic())))
            except queue.Empty:
                if process.poll() is not None:raise RuntimeError('Owned app-server stopped')
                continue
            if message.get('id')==number:
                if 'error' in message:
                    code=message['error'].get('code')
                    raise RuntimeError('Documented account RPC rejected; code='+str(code))
                return message['result']
            if 'id' in message and 'method' in message:
                send(dict(id=message['id'],error=dict(code=-32601,message='Client does not provide authentication or attestation callbacks')))
        raise TimeoutError('Account RPC response timeout')
    def snapshot(result):
        bucket=(result.get('rateLimitsByLimitId') or {}).get('codex') or result.get('rateLimits') or {}
        windows={key:100-max(0,min(100,value['usedPercent'])) for key in ('primary','secondary')
                 if isinstance((value:=bucket.get(key)),dict) and isinstance(value.get('usedPercent'),(int,float))}
        resets=result.get('rateLimitResetCredits') or {}
        details=resets.get('credits') or []
        cards=[c for c in details if c.get('status')=='available' and c.get('resetType')=='codexRateLimits']
        return dict(remaining_percent_by_window=windows,minimum_remaining_percent=min(windows.values()) if windows else None,
                    available_cards=resets.get('availableCount'),available_credit_hashes=[hashlib.sha256(c['id'].encode()).hexdigest() for c in cards],
                    offered_credit_shapes=[dict(id_sha256=hashlib.sha256(c['id'].encode()).hexdigest(),status=c.get('status'),reset_type=c.get('resetType')) for c in details]),cards
    result=dict(source='documented Codex app-server account/rateLimits/read',
                documentation='https://learn.chatgpt.com/docs/app-server',checked_utc=datetime.datetime.now(datetime.timezone.utc).isoformat(),
                consumed=False,no_model_thread_created=True)
    try:
        rpc(0,'initialize',dict(clientInfo=dict(name='codex_quota_policy',version='1.0'),capabilities=dict(experimentalApi=True)))
        send(dict(method='initialized',params={}))
        before,cards=snapshot(rpc(1,'account/rateLimits/read'));result['before']=before
        policy=json.loads(POLICY.read_text())
        result['policy_already_consumed']=policy['reset_consumed']
        if args.consume_if_below_two:
            minimum=before['minimum_remaining_percent']
            approved_hash=policy.get('approved_credit_sha256')
            selected=next((c for c in cards if hashlib.sha256(c['id'].encode()).hexdigest()==approved_hash),None)
            # Some app-server versions return only availableCount. The main
            # host's read endpoint supplied this exact approved credit ID.
            if selected is None and args.credit_id and before.get('available_cards',0)>0:
                if hashlib.sha256(args.credit_id.encode()).hexdigest()!=approved_hash:
                    raise ValueError('Credit differs from the main-host approved fingerprint')
                selected=dict(id=args.credit_id)
            if policy['reset_consumed']:
                result['action']='one_authorized_reset_already_used'
            elif minimum is None or minimum>=2:
                result['action']='threshold_not_met_no_reset'
            elif not selected:
                result['action']='approved_credit_not_available_no_reset'
            else:
                if ATTEMPT.exists():
                    attempt=json.loads(ATTEMPT.read_text())
                    if attempt['credit_sha256']!=approved_hash:raise ValueError('Existing logical redemption differs; preserved')
                else:
                    attempt=dict(idempotency_key=str(uuid.uuid4()),credit_sha256=approved_hash,
                                 before=before,created_utc=datetime.datetime.now(datetime.timezone.utc).isoformat())
                    with ATTEMPT.open('x',encoding='utf-8') as f:json.dump(attempt,f,indent=2)
                response=rpc(2,'account/rateLimitResetCredit/consume',dict(idempotencyKey=attempt['idempotency_key'],creditId=selected['id']))
                outcome=response.get('outcome');result['outcome']=outcome
                if outcome in ('reset','alreadyRedeemed'):
                    policy['reset_consumed']=True;policy['reset_outcome']=outcome
                    policy['reset_idempotency_key']=attempt['idempotency_key']
                    POLICY.write_text(json.dumps(policy,indent=2),encoding='utf-8')
                    result['consumed']=True
                result['after'],_=snapshot(rpc(3,'account/rateLimits/read'))
        else:result['action']='read_only_no_reset_requested'
        policy=json.loads(POLICY.read_text())
        policy['last_verified_remaining_percent']=(result.get('after') or before)['minimum_remaining_percent']
        policy['last_verified_available_cards']=(result.get('after') or before)['available_cards']
        policy['last_verified_source']='documented app-server account RPC'
        POLICY.write_text(json.dumps(policy,indent=2),encoding='utf-8')
        with args.out.open('x',encoding='utf-8') as f:json.dump(result,f,indent=2)
        print(json.dumps(result))
    finally:
        try:process.stdin.close()
        except OSError:pass
        try:process.wait(timeout=5)
        except subprocess.TimeoutExpired:process.terminate();process.wait(timeout=5)


if __name__=='__main__':main()
