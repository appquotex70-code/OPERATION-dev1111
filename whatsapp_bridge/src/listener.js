import { spawn } from 'node:child_process';
import { chmod, mkdir } from 'node:fs/promises';
import { existsSync } from 'node:fs';
import path from 'node:path';
import process from 'node:process';
import { fileURLToPath } from 'node:url';
import makeWASocket, {
  DisconnectReason,
  useMultiFileAuthState,
} from '@whiskeysockets/baileys';
import dotenv from 'dotenv';
import pino from 'pino';
import qrcode from 'qrcode-terminal';

const SCRIPT_DIR = path.dirname(fileURLToPath(import.meta.url));
const PROJECT_DIR = path.resolve(SCRIPT_DIR, '../..');
const BOT_DIR = path.join(PROJECT_DIR, 'bot');
const BOT_ENV_PATH = path.join(BOT_DIR, '.env');

if (existsSync(BOT_ENV_PATH)) {
  dotenv.config({ path: BOT_ENV_PATH });
} else if (!process.env.BOT_TOKEN?.trim()) {
  throw new Error(`Bot environment file not found: ${BOT_ENV_PATH}`);
}

const selectedGroupId = process.env.WHATSAPP_GROUP_ID?.trim() ?? '';
const configuredSessionDir = process.env.WHATSAPP_SESSION_DIR?.trim();
const SESSION_DIR =
  configuredSessionDir || path.join(SCRIPT_DIR, '../.session');
const preferredPython = process.env.PYTHON_EXECUTABLE?.trim();
const venvPython = path.join(
  BOT_DIR,
  '.venv',
  process.platform === 'win32' ? 'Scripts/python.exe' : 'bin/python',
);
const pythonExecutable = preferredPython || (existsSync(venvPython) ? venvPython : 'python3');
const authDirectory = path.resolve(SESSION_DIR);
const logger = pino({ level: 'silent' });
let reconnectTimer;
let reconnectDelayMs = 1000;
let stopping = false;
let activeSocket;

if (preferredPython && !existsSync(preferredPython)) {
  throw new Error(`PYTHON_EXECUTABLE does not exist: ${preferredPython}`);
}

const extractText = (message) => {
  let content = message;
  while (content?.ephemeralMessage?.message) {
    content = content.ephemeralMessage.message;
  }
  return (
    content?.conversation ??
    content?.extendedTextMessage?.text ??
    content?.imageMessage?.caption ??
    content?.videoMessage?.caption ??
    content?.documentMessage?.caption ??
    null
  );
};

const messageTimestamp = (message) => {
  const rawTimestamp = message.messageTimestamp;
  const seconds =
    rawTimestamp && typeof rawTimestamp.toNumber === 'function'
      ? rawTimestamp.toNumber()
      : Number(rawTimestamp);
  return Number.isFinite(seconds) && seconds > 0
    ? new Date(seconds * 1000).toISOString()
    : new Date().toISOString();
};

const runPythonWorker = (payload) =>
  new Promise((resolve, reject) => {
    const child = spawn(pythonExecutable, ['-m', 'app.tt_worker'], {
      cwd: BOT_DIR,
      env: process.env,
      stdio: ['pipe', 'pipe', 'pipe'],
    });
    let stdout = '';
    let stderr = '';

    child.stdout.setEncoding('utf8');
    child.stderr.setEncoding('utf8');
    child.stdout.on('data', (chunk) => {
      stdout += chunk;
    });
    child.stderr.on('data', (chunk) => {
      stderr += chunk;
    });
    child.once('error', reject);
    child.once('close', (code) => {
      if (code !== 0) {
        reject(
          new Error(
            `TT worker exited with code ${code}: ${stderr.trim() || stdout.trim()}`,
          ),
        );
        return;
      }
      try {
        resolve(JSON.parse(stdout));
      } catch (error) {
        reject(new Error(`TT worker returned invalid JSON: ${error.message}`));
      }
    });
    child.stdin.end(JSON.stringify(payload));
  });

const printParticipatingGroups = async (socket) => {
  const groups = await socket.groupFetchAllParticipating();
  const entries = Object.values(groups)
    .map((group) => ({ id: group.id, subject: group.subject || '(নাম নেই)' }))
    .filter((group) => group.id)
    .sort((left, right) => left.subject.localeCompare(right.subject));

  console.log('\nআপনি যে WhatsApp গ্রুপগুলোতে আছেন:');
  for (const group of entries) {
    console.log(`- ${group.subject} | ${group.id}`);
  }

  if (!selectedGroupId) {
    console.log(
      '\nশুধু GPI-BL Ops CHATTOGRAM গ্রুপের ID bot/.env-এর WHATSAPP_GROUP_ID-তে বসিয়ে listener পুনরায় চালু করুন।',
    );
    return new Map();
  }

  const selectedGroup = entries.find((group) => group.id === selectedGroupId);
  if (!selectedGroup) {
    console.error(
      `Configured WHATSAPP_GROUP_ID আপনার joined group list-এ নেই: ${selectedGroupId}`,
    );
  } else {
    console.log(`\nশুধু এই গ্রুপটি শোনা হবে: ${selectedGroup.subject}`);
  }
  return new Map(entries.map((group) => [group.id, group.subject]));
};

const processIncomingMessage = async (message, groupSubjects, socket) => {
  const chatId = message.key?.remoteJid;
  if (
    !selectedGroupId ||
    chatId !== selectedGroupId ||
    message.key?.fromMe ||
    !message.key?.id
  ) {
    return;
  }

  const text = extractText(message.message);
  if (!text) {
    return;
  }

  let groupName = groupSubjects.get(chatId);
  if (!groupName) {
    const metadata = await socket.groupMetadata(chatId);
    groupName = metadata.subject || chatId;
    groupSubjects.set(chatId, groupName);
  }
  const senderId = message.key.participant || message.pushName || 'unknown';
  const payload = {
    text,
    source_chat_id: chatId,
    source_message_id: message.key.id,
    source_sender_id: senderId,
    sender_name: message.pushName || senderId,
    source_group_name: groupName,
    received_at: messageTimestamp(message),
  };
  const result = await runPythonWorker(payload);

  if (result.status === 'notified') {
    console.log(
      `TT saved/notified: ${result.site_codes.join(', ')} (${result.admins_notified} Admin)`,
    );
  } else if (result.status === 'saved_without_admin_recipient') {
    console.error(
      `TT saved but no Telegram Admin recipient is registered: ${result.site_codes.join(', ')}`,
    );
  } else if (result.status === 'notification_failed') {
    console.error(
      `TT saved but Telegram notification failed for ${result.failed_recipients} recipient(s).`,
    );
  } else if (result.status === 'duplicate') {
    console.log('Duplicate WhatsApp message ignored by TT database.');
  }
};

const scheduleReconnect = () => {
  if (stopping || reconnectTimer) {
    return;
  }
  const delay = reconnectDelayMs;
  reconnectDelayMs = Math.min(reconnectDelayMs * 2, 30000);
  console.log(`WhatsApp reconnect হবে ${Math.ceil(delay / 1000)} সেকেন্ড পরে...`);
  reconnectTimer = setTimeout(() => {
    reconnectTimer = undefined;
    connect().catch((error) => {
      console.error('WhatsApp connection setup failed:', error);
      scheduleReconnect();
    });
  }, delay);
};

const connect = async () => {
  const { state, saveCreds } = await useMultiFileAuthState(authDirectory);
  const socket = makeWASocket({
    auth: state,
    logger,
    printQRInTerminal: false,
    syncFullHistory: false,
    markOnlineOnConnect: false,
  });
  activeSocket = socket;
  let groupSubjects = new Map();
  let groupListShown = false;

  socket.ev.on('creds.update', saveCreds);
  socket.ev.on('connection.update', (update) => {
    if (update.qr) {
      console.log('\nWhatsApp-এ scan করার জন্য QR কোড:');
      console.log('OPERATION_QR_OUTPUT_BEGIN');
      qrcode.generate(update.qr, { small: true });
      console.log('OPERATION_QR_OUTPUT_END');
    }

    if (update.connection === 'open') {
      reconnectDelayMs = 1000;
      console.log('WhatsApp connected (listen-only).');
      if (!groupListShown) {
        groupListShown = true;
        printParticipatingGroups(socket)
          .then((groups) => {
            groupSubjects = groups;
          })
          .catch((error) => {
            console.error('WhatsApp group list পাওয়া যায়নি:', error);
          });
      }
    }

    if (update.connection === 'close') {
      const statusCode = update.lastDisconnect?.error?.output?.statusCode;
      if (statusCode === DisconnectReason.loggedOut) {
        stopping = true;
        console.error(
          'WhatsApp session logged out. Listener বন্ধ; session মুছে না ফেলে কারণ যাচাই করুন এবং প্রয়োজন হলে পুনরায় QR scan করুন।',
        );
        process.exitCode = 1;
        return;
      }
      scheduleReconnect();
    }
  });

  socket.ev.on('messages.upsert', ({ messages, type }) => {
    if (type !== 'notify') {
      return;
    }
    for (const message of messages) {
      processIncomingMessage(message, groupSubjects, socket).catch((error) => {
        console.error('Incoming WhatsApp message process করা যায়নি:', error);
      });
    }
  });
};

await mkdir(authDirectory, { recursive: true, mode: 0o700 });
if (process.platform !== 'win32') {
  await chmod(authDirectory, 0o700);
}
console.log('WhatsApp listener starting. এটি কোনো WhatsApp message পাঠায় না।');
if (!selectedGroupId) {
  console.log('প্রথমে login করে গ্রুপের নাম ও ID দেখুন; কোনো message process হবে না।');
}
connect().catch((error) => {
  console.error('WhatsApp connection setup failed:', error);
  scheduleReconnect();
});

const shutdown = () => {
  stopping = true;
  if (reconnectTimer) {
    clearTimeout(reconnectTimer);
  }
  console.log('\nListener বন্ধ করা হচ্ছে; saved WhatsApp session রাখা হবে।');
  if (activeSocket) {
    activeSocket
      .end(undefined)
      .then(() => process.exit(0))
      .catch((error) => {
        console.error('WhatsApp socket বন্ধ করা যায়নি:', error);
        process.exit(1);
      });
    return;
  }
  process.exit(0);
};

process.once('SIGINT', shutdown);
process.once('SIGTERM', shutdown);
