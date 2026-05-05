'use strict';

describe('node scaffold smoke', () => {
    it('exposes a VERSION string and resolves onnxruntime-node InferenceSession', () => {
        const { VERSION } = require('../src/index.js');
        expect(typeof VERSION).toBe('string');
        expect(VERSION.length).toBeGreaterThan(0);

        const ort = require('onnxruntime-node');
        expect(typeof ort.InferenceSession).toBe('function');
        expect(typeof ort.Tensor).toBe('function');
    });
});
