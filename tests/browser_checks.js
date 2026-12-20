const assert = require('node:assert/strict');
const vm = require('node:vm');
const fs = require('node:fs');

const [mode, ...args] = process.argv.slice(2);
const html = fs.readFileSync(0, 'utf8');
const scripts = [...html.matchAll(/<script(?:\s[^>]*)?>([\s\S]*?)<\/script>/gi)].map(m => m[1]);
const script = scripts.find(s => s.includes(mode === 'stats' ? 'function handleSuggestionError' : 'function calculateTypeEffectiveness'));
assert.ok(script, 'expected inline app script');

if (mode === 'stats') {
    const payload = args[0];
    const message = { textContent: '' };
    const errorDiv = { innerHTML: '', querySelector(selector) { assert.equal(selector, 'span'); return message; } };
    const context = {
        document: {
            getElementById(id) { return id === 'error-message' ? errorDiv : null; },
            addEventListener() {},
            querySelector() { return { offsetHeight: 0 }; }
        },
        window: {}, history: {}, localStorage: {},
        fetch() { return new Promise(() => {}); },
        setTimeout() {}, console
    };
    vm.createContext(context);
    vm.runInContext(script, context);
    vm.runInContext(`handleSuggestionError('not found', ${JSON.stringify(payload)})`, context);
    assert.ok(!errorDiv.innerHTML.includes(payload), 'attacker markup entered the HTML parser');
    assert.equal(message.textContent, `Pokémon ${payload} could not be found. Please enter a new name.`);
} else if (mode === 'types') {
    const context = {
        document: { getElementById() { return { addEventListener() {} }; } }, window: {},
        fetch() { return new Promise(() => {}); }, console
    };
    vm.createContext(context);
    vm.runInContext(script, context);
    const chart = JSON.parse(fs.readFileSync(args[0], 'utf8'));
    const [first, second] = args.slice(1);
    const result = vm.runInContext(`calculateTypeEffectiveness(${JSON.stringify([chart[first], chart[second]])})`, context);
    assert.ok(result.immune.includes('ground'), `${first}/${second}: ground must be immune`);
    assert.ok(!result.normal_effective.includes('ground'), 'ground cannot also be neutral');
    console.log(JSON.stringify(result));
} else {
    throw new Error(`Unknown mode: ${mode}`);
}
