module.exports = {
    root: true,
    env: {
        node: true,
        es2022: true
    },
    parserOptions: {
        ecmaVersion: 2022,
        sourceType: 'script'
    },
    plugins: ['prettier'],
    extends: ['eslint:recommended', 'plugin:prettier/recommended'],
    ignorePatterns: ['node_modules/', 'coverage/'],
    overrides: [
        {
            files: ['*.mjs'],
            parserOptions: {
                sourceType: 'module'
            }
        },
        {
            files: ['test/**/*.js'],
            env: {
                node: true
            },
            globals: {
                describe: 'readonly',
                it: 'readonly',
                expect: 'readonly',
                beforeEach: 'readonly',
                afterEach: 'readonly',
                beforeAll: 'readonly',
                afterAll: 'readonly'
            }
        }
    ]
};
