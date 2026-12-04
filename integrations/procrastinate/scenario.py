#!/usr/bin/env python3
"""Owned, disposable PostgreSQL/Procrastinate recovery experiment; never production."""
import argparse
import asyncio
import datetime
import hashlib
import importlib.metadata
import json
import os
from pathlib import Path
import platform
import re
import secrets
import signal
import subprocess
import sys
import time
import traceback

import procrastinate
import psycopg
from psycopg import sql

ROOT = Path(__file__).resolve().parents[2]
CASES = (
    ('healthy', 'atomic', 'none', True, 0),
    ('retry_before_effect', 'naive', 'before_effect', True, 0),
    ('retry_after_effect', 'naive', 'after_effect', True, 1),
    ('atomic_receipt_retry', 'atomic', 'after_effect', True, 0),
    ('retrofit_without_reconciliation', 'naive', 'after_effect', True, 1),
    ('reconcile_then_retry', 'naive', 'after_effect', True, 0),
    ('split_receipt_retry', 'split', 'after_receipt', True, 1),
    ('no_repair', 'naive', 'before_effect', False, 1),
)


def write(path, value):
    path.write_text(json.dumps(value, indent=2) + '\n')


def parameters(schema=None):
    host = os.environ.get('PGHOST', '')
    database = os.environ.get('PGDATABASE', '')
    if host not in ('127.0.0.1', 'localhost') or database != 'opsim_integration':
        raise ValueError('requires disposable loopback PGHOST and PGDATABASE=opsim_integration')
    result = dict(host=host, port=int(os.environ['PGPORT']), dbname=database,
                  user=os.environ['PGUSER'], password=os.environ['PGPASSWORD'], connect_timeout=5)
    if schema is not None:
        if not re.fullmatch(r'opsim_it_[0-9a-f]{16}', schema):
            raise ValueError('invalid owned schema name')
        result['options'] = '-csearch_path=' + schema
    return result


async def barrier(directory, cut, stage, operation_id):
    directory = Path(directory)
    if cut == stage and (directory / 'armed').exists():
        write(directory / 'barrier.json', {'stage': stage, 'id': operation_id})
        await asyncio.Event().wait()


def application(schema):
    app = procrastinate.App(connector=procrastinate.PsycopgConnector(
        kwargs=parameters(schema), min_size=1, max_size=3))

    @app.task(name='opsim_effect')
    async def effect(operation_id, payload, mode, directory, cut):
        policy = Path(directory) / 'recovery-policy.json'
        if policy.exists():
            value = json.loads(policy.read_text())
            if set(value) != {'mode'}:
                raise ValueError('invalid test-application recovery policy')
            mode = value['mode']
        if mode not in ('naive', 'atomic', 'split'):
            raise ValueError('unknown task transaction mode')
        await barrier(directory, cut, 'before_effect', operation_id)
        if mode == 'split':
            async with await psycopg.AsyncConnection.connect(**parameters(schema)) as conn:
                cursor = await conn.execute('INSERT INTO opsim_receipts VALUES (%s,%s) ON CONFLICT DO NOTHING RETURNING id',
                                            (operation_id, payload))
                new = await cursor.fetchone()
            if new is None:
                return
            # Deliberately unsafe: receipt commits separately from its effect.
            await barrier(directory, cut, 'after_receipt', operation_id)
        async with await psycopg.AsyncConnection.connect(**parameters(schema)) as conn:
            apply = True
            if mode == 'atomic':
                cursor = await conn.execute('INSERT INTO opsim_receipts VALUES (%s,%s) ON CONFLICT DO NOTHING RETURNING id',
                                            (operation_id, payload))
                apply = await cursor.fetchone() is not None
                if not apply:
                    row = await (await conn.execute('SELECT payload FROM opsim_receipts WHERE id=%s',
                                                    (operation_id,))).fetchone()
                    if row is None or row[0] != payload:
                        raise ValueError('conflicting receipt payload')
            if apply:
                await conn.execute('INSERT INTO opsim_effects(id,payload) VALUES (%s,%s)', (operation_id, payload))
        # This barrier is reached after the business transaction commits, before
        # returning to Procrastinate's separate job-completion transaction.
        await barrier(directory, cut, 'after_effect', operation_id)

    return app, effect


class OwnedWorker:
    def __init__(self, schema, directory, number):
        self.log_path = directory / ('worker-' + str(number) + '.log')
        self.log = self.log_path.open('w')
        self.process = subprocess.Popen([sys.executable, str(Path(__file__).resolve()), '--worker', schema],
                                        stdout=self.log, stderr=self.log)
        try:
            self.pidfd = os.pidfd_open(self.process.pid)
        except BaseException:
            if self.process.poll() is None:
                self.process.kill()
            self.process.wait(timeout=5)
            self.log.close()
            raise

    def kill(self):
        if self.process.poll() is None:
            signal.pidfd_send_signal(self.pidfd, signal.SIGKILL)
        return self.process.wait(timeout=5)

    async def finish(self):
        deadline = time.monotonic() + 20
        while self.process.poll() is None:
            if time.monotonic() > deadline:
                raise TimeoutError('owned worker did not finish; no recovery verdict')
            await asyncio.sleep(.05)
        if self.process.returncode != 0:
            raise RuntimeError('worker failed: ' + self.log_path.read_text())

    def close(self):
        try:
            self.kill()
        finally:
            os.close(self.pidfd)
            self.log.close()


async def snapshot(schema, checkpoint):
    async with await psycopg.AsyncConnection.connect(**parameters(schema)) as conn:
        await conn.execute('SET TRANSACTION ISOLATION LEVEL REPEATABLE READ READ ONLY')
        effects = await (await conn.execute('SELECT id,payload FROM opsim_effects ORDER BY sequence')).fetchall()
        jobs = await (await conn.execute('SELECT id,status::text,args FROM procrastinate_jobs ORDER BY id')).fetchall()
    observation = {'checkpoint': checkpoint,
                   'effects': [{'id': i, 'payload': p} for i, p in effects],
                   'pending': [{'id': args['operation_id'], 'payload': args['payload']}
                               for _, status, args in jobs if status != 'succeeded']}
    return observation, [{'id': i, 'status': status} for i, status, _ in jobs]


async def one_case(case, output):
    name, mode, cut, retry, expected_exit = case
    directory = output / name
    directory.mkdir(mode=0o700)
    schema = 'opsim_it_' + secrets.token_hex(8)
    nonce = secrets.token_hex(24)
    record = {'case': name, 'schema': schema, 'expected_exit': expected_exit, 'mode': mode,
              'cut': cut, 'matched': False, 'workers': [], 'cleanup': False}
    workers = []
    created = False
    try:
        async with await psycopg.AsyncConnection.connect(**parameters()) as conn:
            await conn.execute(sql.SQL('CREATE SCHEMA {}').format(sql.Identifier(schema)))
            await conn.execute(sql.SQL('CREATE TABLE {}._opsim_owner(nonce text NOT NULL)').format(sql.Identifier(schema)))
            await conn.execute(sql.SQL('INSERT INTO {}._opsim_owner VALUES (%s)').format(sql.Identifier(schema)), (nonce,))
        created = True
        app, task = application(schema)
        async with app.open_async():
            await app.schema_manager.apply_schema_async()
            async with await psycopg.AsyncConnection.connect(**parameters(schema)) as conn:
                await conn.execute('CREATE TABLE opsim_effects(sequence bigserial PRIMARY KEY,id text NOT NULL,payload text NOT NULL)')
                await conn.execute('CREATE TABLE opsim_receipts(id text PRIMARY KEY,payload text NOT NULL)')
            operation = {'id': 'operation-0001', 'payload': 'business-effect:17', 'acknowledged': True}
            job_id = await task.defer_async(operation_id=operation['id'], payload=operation['payload'],
                                           mode=mode, directory=str(directory), cut=cut)
            write(directory / 'witness-before-worker.json', {'job_id': job_id, 'operations': [operation]})
            witness_hash = hashlib.sha256((directory / 'witness-before-worker.json').read_bytes()).hexdigest()
            if cut != 'none':
                (directory / 'armed').touch()
            first = OwnedWorker(schema, directory, 1)
            workers.append(first)
            if cut == 'none':
                await first.finish()
            else:
                deadline = time.monotonic() + 20
                while not (directory / 'barrier.json').exists():
                    if first.process.poll() is not None:
                        raise RuntimeError('worker exited before barrier: ' + first.log_path.read_text())
                    if time.monotonic() > deadline:
                        raise TimeoutError('crash barrier was not reached')
                    await asyncio.sleep(.05)
                reached = json.loads((directory / 'barrier.json').read_text())
                if reached != {'stage': cut, 'id': operation['id']}:
                    raise ValueError('wrong crash barrier')
                record['forced_worker_exit'] = first.kill()
                if record['forced_worker_exit'] != -signal.SIGKILL:
                    raise RuntimeError('owned worker was not killed as intended')
                (directory / 'armed').unlink()
                crashed, states = await snapshot(schema, 'after_repair')
                expected_count = 1 if cut == 'after_effect' else 0
                expected_effects = [{'id': operation['id'], 'payload': operation['payload']}] if expected_count else []
                if crashed['effects'] != expected_effects or states != [{'id': job_id, 'status': 'doing'}]:
                    raise ValueError('intended committed-effect/stalled-job boundary was not observed')
                record['at_crash'] = {'effects': crashed['effects'], 'jobs': states}
                if retry:
                    if name == 'reconcile_then_retry':
                        # All test writers are stopped. Backfill only a confirmed,
                        # singular matching business effect before enabling dedup.
                        async with await psycopg.AsyncConnection.connect(**parameters(schema)) as conn:
                            rows = await (await conn.execute('SELECT id,payload FROM opsim_effects ORDER BY sequence')).fetchall()
                            if rows != [(operation['id'], operation['payload'])]:
                                raise ValueError('reconciliation evidence is not one matching effect')
                            await conn.execute('INSERT INTO opsim_receipts VALUES (%s,%s)',
                                               (operation['id'], operation['payload']))
                        record['reconciliation'] = {'confirmed_effects': crashed['effects'],
                                                    'receipt_backfilled_before_retry': True}
                    if name in ('retrofit_without_reconciliation', 'reconcile_then_retry'):
                        write(directory / 'recovery-policy.json', {'mode': 'atomic'})
                    deadline = time.monotonic() + 5
                    while True:
                        stalled = list(await app.job_manager.get_stalled_jobs(seconds_since_heartbeat=.1,
                                                                            task_name='opsim_effect'))
                        if stalled:
                            break
                        if time.monotonic() > deadline:
                            raise TimeoutError('confirmed-dead worker job was not detected as stalled')
                        await asyncio.sleep(.05)
                    if [job.id for job in stalled] != [job_id]:
                        raise ValueError('unexpected stalled-job selection')
                    await app.job_manager.retry_job(stalled[0])
                    recovery = OwnedWorker(schema, directory, 2)
                    workers.append(recovery)
                    await recovery.finish()
            before, states = await snapshot(schema, 'after_repair')
            record['all_jobs_succeeded'] = states == [{'id': job_id, 'status': 'succeeded'}]
            record['jobs_after_repair'] = states
            restarted = OwnedWorker(schema, directory, 3)
            workers.append(restarted)
            await restarted.finish()
            after, _ = await snapshot(schema, 'after_restart')
            bundle = {'schema': 'opsim-recovery-evidence/v1', 'scope': schema,
                      'operations': [operation], 'observations': [before, after]}
            write(directory / 'evidence.json', bundle)
            result = subprocess.run([sys.executable, str(ROOT / 'recovery_check.py'), str(directory / 'evidence.json')],
                                    capture_output=True, text=True, timeout=5)
            verdict = json.loads(result.stdout)
            write(directory / 'check.json', verdict)
            record.update(exit_code=result.returncode, verdict=verdict['status'], stdout=result.stdout,
                          stderr=result.stderr, source_witness_unchanged=witness_hash == hashlib.sha256(
                              (directory / 'witness-before-worker.json').read_bytes()).hexdigest())
            record['matched'] = (result.returncode == expected_exit and record['source_witness_unchanged']
                                 and record['all_jobs_succeeded'] == (name != 'no_repair'))
    except Exception as error:
        record.update(error=type(error).__name__ + ': ' + str(error), traceback=traceback.format_exc())
    finally:
        for worker in workers:
            try:
                worker.close()
                record['workers'].append({'pid': worker.process.pid, 'exit_code': worker.process.returncode,
                                          'stopped': worker.process.poll() is not None})
            except Exception as error:
                record.setdefault('cleanup_errors', []).append(str(error))
        if created:
            try:
                async with await psycopg.AsyncConnection.connect(**parameters()) as conn:
                    row = await (await conn.execute(sql.SQL('SELECT nonce FROM {}._opsim_owner').format(
                        sql.Identifier(schema)))).fetchone()
                    if row != (nonce,):
                        raise ValueError('owned schema marker mismatch; refusing cleanup')
                    await conn.execute(sql.SQL('DROP SCHEMA {} CASCADE').format(sql.Identifier(schema)))
                record['cleanup'] = True
            except Exception as error:
                record.setdefault('cleanup_errors', []).append(str(error))
        record['matched'] = record['matched'] and record['cleanup'] and not record.get('cleanup_errors')
        write(directory / 'result.json', record)
    return record


async def run(output):
    output = output.resolve()
    output.mkdir(mode=0o700, parents=False, exist_ok=False)
    parameters()
    if importlib.metadata.version('procrastinate') != '3.12.0':
        raise ValueError('this integration is pinned to Procrastinate 3.12.0')
    async with await psycopg.AsyncConnection.connect(**parameters()) as conn:
        server = (await (await conn.execute('SHOW server_version')).fetchone())[0]
    source_paths = [Path(__file__), ROOT / 'recovery_check.py', Path(__file__).with_name('requirements.txt')]
    hashes = {str(path.relative_to(ROOT)): hashlib.sha256(path.read_bytes()).hexdigest() for path in source_paths}
    report = {'schema': 'opsim-procrastinate-integration/v1', 'internal_automation': True,
              'independent_review_completed': False, 'outside_team_adoption': False,
              'third_party_queue': 'procrastinate==3.12.0',
              'upstream_source_commit': '0a47a4c1a6b56161cabef6d44cbe15d401f2fb58',
              'environment': {'python': sys.version, 'postgresql': server, 'kernel': platform.release(),
                              'packages': {d.metadata['Name']: d.version for d in importlib.metadata.distributions()}},
              'source_sha256': hashes, 'cases': [], 'passed': False,
              'started_at': datetime.datetime.now(datetime.timezone.utc).isoformat()}
    for case in CASES:
        report['cases'].append(await one_case(case, output))
        write(output / 'validation.json', report)
    report['source_unchanged'] = all(hashlib.sha256((ROOT / path).read_bytes()).hexdigest() == digest
                                   for path, digest in hashes.items())
    report['passed'] = report['source_unchanged'] and all(c['matched'] for c in report['cases'])
    report['ended_at'] = datetime.datetime.now(datetime.timezone.utc).isoformat()
    write(output / 'validation.json', report)
    print(json.dumps({'passed': report['passed'], 'cases': len(report['cases']), 'report': str(output / 'validation.json')}))
    return 0 if report['passed'] else 1


async def worker(schema):
    app, _ = application(schema)
    async with app.open_async():
        await app.run_worker_async(wait=False, concurrency=1, fetch_job_polling_interval=.1,
                                   update_heartbeat_interval=.1, stalled_worker_timeout=5)


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--output', type=Path)
    parser.add_argument('--worker', help=argparse.SUPPRESS)
    args = parser.parse_args()
    if args.worker:
        asyncio.run(worker(args.worker))
    else:
        if args.output is None:
            parser.error('--output must name a new private evidence directory')
        raise SystemExit(asyncio.run(run(args.output)))
