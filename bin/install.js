#!/usr/bin/env node

const fs = require('fs');
const path = require('path');
const os = require('os');

console.log('🏛️  Installing arch-wiki AI Skill (v2.1.0)...\n');

const rootDir = path.join(__dirname, '..');
const skillFile = path.join(rootDir, 'SKILL.md');
const templateFile = path.join(rootDir, 'templates', 'build_html.py');
const overridesExample = path.join(rootDir, 'templates', 'arch_overrides.example.py');

if (!fs.existsSync(skillFile)) {
    console.error('❌ Error: SKILL.md not found in package root.');
    process.exit(1);
}

const homeDir = os.homedir();
const targets = [
    // Always install into Antigravity primary config skills + legacy path & Claude Code
    { name: 'Antigravity AI Agent (Config Skills)', path: path.join(homeDir, '.gemini', 'config', 'skills', 'arch-wiki'), always: true },
    { name: 'Antigravity AI Agent (Legacy Skills)', path: path.join(homeDir, '.gemini', 'antigravity', 'skills', 'arch-wiki'), always: true },
    { name: 'Claude Code', path: path.join(homeDir, '.claude', 'skills', 'arch-wiki'), always: true },
    // Install into Cursor, Codex, and OpenCode when their config root exists
    { name: 'Cursor', path: path.join(homeDir, '.cursor', 'skills', 'arch-wiki'), parentCheck: path.join(homeDir, '.cursor') },
    { name: 'OpenAI Codex', path: path.join(homeDir, '.codex', 'skills', 'arch-wiki'), parentCheck: path.join(homeDir, '.codex') },
    { name: 'OpenCode', path: path.join(homeDir, '.config', 'opencode', 'skills', 'arch-wiki'), parentCheck: path.join(homeDir, '.config', 'opencode') },
];

// Local Workspace Target (if run inside a target project)
const cwdSkillPath = path.join(process.cwd(), '.skills', 'arch-wiki');
if (process.cwd() !== rootDir) {
    targets.push({ name: 'Local Project Workspace (.skills/arch-wiki)', path: cwdSkillPath, always: true });
}

let installedCount = 0;

targets.forEach(target => {
    if (!target.always && target.parentCheck && !fs.existsSync(target.parentCheck)) {
        return;
    }
    try {
        if (!fs.existsSync(target.path)) {
            fs.mkdirSync(target.path, { recursive: true });
        }

        // Copy SKILL.md
        fs.copyFileSync(skillFile, path.join(target.path, 'SKILL.md'));

        // Copy build_html.py (and the override-hook example) if templates exist
        if (fs.existsSync(templateFile)) {
            const templatesDir = path.join(target.path, 'templates');
            if (!fs.existsSync(templatesDir)) {
                fs.mkdirSync(templatesDir, { recursive: true });
            }
            fs.copyFileSync(templateFile, path.join(templatesDir, 'build_html.py'));
            if (fs.existsSync(overridesExample)) {
                fs.copyFileSync(overridesExample, path.join(templatesDir, 'arch_overrides.example.py'));
            }
        }

        console.log(`✅ Installed arch-wiki to ${target.name}:`);
        console.log(`   └─ ${target.path}\n`);
        installedCount++;
    } catch (err) {
        console.warn(`⚠️ Could not write to ${target.name}: ${err.message}`);
    }
});

if (installedCount > 0) {
    console.log('🎉 arch-wiki Skill Installation Complete!');
    console.log('\n💡 Usage in AI Chat / Agent:');
    console.log('   Simply prompt your AI assistant:');
    console.log('   "Run arch-wiki skill to generate architecture documentation for this project"\n');
} else {
    console.error('❌ Skill installation failed. Please check folder permissions.');
}
