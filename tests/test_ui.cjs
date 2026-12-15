const { test } = require('node:test');
const assert = require('node:assert/strict');
const fs = require('node:fs');
const path = require('node:path');
const vm = require('node:vm');

const html = fs.readFileSync(path.join(__dirname, '..', 'index.html'), 'utf8');
const script = html.match(/<script>([\s\S]*?)<\/script>/)?.[1];
assert.ok(script, 'inline application script exists');
new vm.Script(script);

const head = script.split("form.addEventListener('input'")[0];
const scope = { document: { getElementById: () => ({}) } };
vm.runInNewContext(head + '\nglobalThis.exports={validate,musePrompt,testPrompt,textSample,allMuted};', scope);
const { validate, musePrompt, testPrompt, textSample, allMuted } = scope.exports;

function config() {
  return {
    version: 1, timezone: '+08:00', mode: 'balanced', quiet_start: '00:00',
    quiet_end: '08:00', day_min: 'orange', night_min: 'red', red_score: 90,
    orange_score: 75, daily_limit: 3, delay_minutes: 3, topics: ['AI 新品'],
    nickname: '朋友', voice_engine: 'auto', voice_name: '', style: '可爱俏皮',
    opener: '号外号外！', allow_standard_alarm: false,
  };
}

test('default export contract and alternate timezones', () => {
  assert.equal(validate(config()).timezone, '+08:00');
  for (const timezone of ['-05:00', 'Asia/Shanghai', 'America/New_York']) {
    assert.equal(validate({ ...config(), timezone }).timezone, timezone);
  }
  for (const timezone of ['+14:01', '+99:00', 'Mars/Olympus']) {
    assert.throws(() => validate({ ...config(), timezone }));
  }
});

test('score, schedule, and topic checks reject invalid configurations', () => {
  assert.throws(() => validate({ ...config(), orange_score: 90 }));
  assert.throws(() => validate({ ...config(), quiet_end: '00:00' }));
  assert.throws(() => validate({ ...config(), topics: [] }));
  assert.throws(() => validate({ ...config(), topics: ['x'.repeat(81)] }));
  assert.throws(() => validate({ ...config(), topics: [' AI 新品'] }));
  assert.throws(() => validate({ ...config(), mode: 'quiet' }));
  assert.throws(() => validate({ ...config(), extra: 'ignored' }));
});

test('Muse configuration uses selected timezone and starts delay after assessment', () => {
  const text = musePrompt({ ...config(), timezone: 'Asia/Shanghai' });
  assert.match(text, /Asia\/Shanghai 时区/);
  assert.match(text, /完成判级核验后延迟 3 分钟/);
  assert.doesNotMatch(text, /事件发生后延迟/);
});

test('voice test uses relative time and never requests deletion', () => {
  const text = testPrompt(config());
  assert.match(text, /收到本条指令起 3 分钟后/);
  assert.match(text, /手机本地时间/);
  assert.match(text, /虚构语音测试/);
  assert.match(text, /只朗读引号内原文，不加前后缀/);
  assert.doesNotMatch(text, /\d{4}-\d{2}-\d{2} \d{2}:\d{2}/);
  assert.doesNotMatch(text, /删除/);
});

test('Muse-only option and four style samples stay fictional', () => {
  const muse = { ...config(), voice_engine: 'muse' };
  const instruction = testPrompt(muse);
  assert.match(instruction, /请用Muse 内置语音/);
  assert.doesNotMatch(instruction, /Fish Audio/);
  const samples = ['可爱俏皮', '简洁专业', '沉稳管家', '轻松活泼']
    .map(style => textSample({ ...muse, style }));
  assert.equal(new Set(samples).size, 4);
  for (const sample of samples) {
    assert.match(sample, /虚构试音/);
    assert.match(sample, /视频创作工具/);
    assert.doesNotMatch(sample, /哨兵已经准备好|今晚只会/);
  }
  const quiet = { ...muse, mode: 'quiet', day_min: 'red', night_min: 'off' };
  assert.match(musePrompt(quiet), /安静时段最低 关闭提醒/);
});

test('off and custom double-off remain silent without alarm test instructions', () => {
  for (const settings of [
    { mode: 'off', day_min: 'off', night_min: 'off' },
    { mode: 'custom', day_min: 'off', night_min: 'off' },
  ]) {
    const c = { ...config(), ...settings };
    assert.equal(validate(c), c);
    assert.equal(allMuted(c), true);
    assert.throws(() => testPrompt(c), /不提供测试闹钟/);
    const text = musePrompt(c);
    assert.match(text, /全天静默/);
    assert.match(text, /红色、橙色、黄色、绿色信号都不提醒/);
    assert.match(text, /不主动推送摘要或消息/);
    assert.match(text, /不要创建或重试闹钟/);
    assert.match(text, /不要擅自取消、修改或删除已有闹钟/);
    assert.doesNotMatch(text, /完成判级核验后延迟/);
  }
  assert.throws(() => validate({ ...config(), mode: 'off' }), /预设模式与提醒级别不一致/);
});
