import test from 'node:test'
import assert from 'node:assert/strict'
import { needsAction, operationalStatus } from '../src/utils/operations.ts'
import { formatDurationDays, formatMinutes } from '../src/utils/time.ts'
import { parseCsvPreview } from '../src/utils/csv.ts'

test('strict six-hour threshold',()=>{assert.equal(needsAction(0.25),false);assert.equal(needsAction(0.25001),true);assert.equal(operationalStatus(0.1),'Monitor')})
test('time formatting',()=>{assert.equal(formatDurationDays(1.25),'1 day 6 hr');assert.equal(formatMinutes(90),'1 hr 30 min');assert.equal(formatDurationDays(-1),'0 hr')})
test('CSV BOM, quoted comma and escaped quote',()=>{assert.deepEqual(parseCsvPreview('\uFEFFname,note\r\nA,"x,y"\r\nB,"a""b"'),[['name','note'],['A','x,y'],['B','a"b']])})
test('CSV embedded newline',()=>{assert.deepEqual(parseCsvPreview('a,b\n"one\ntwo",3'),[['a','b'],['one\ntwo','3']])})
test('CSV partial file sample drops incomplete record',()=>{assert.deepEqual(parseCsvPreview('a,b\n1,2\n3,',true),[['a','b'],['1','2']])})
test('CSV preview limited to header and five records',()=>{assert.equal(parseCsvPreview('a\n1\n2\n3\n4\n5\n6\n7').length,6)})
test('empty CSV has no preview',()=>{assert.deepEqual(parseCsvPreview(''),[])})
