import { defineConfig } from 'vite';
import { resolve } from 'path';
import fs from 'fs';
import os from 'os';
import path from 'path';
import { execFile } from 'child_process';

function registerMp4Route(server, routePath, vfFilter, ffmpegBin) {
  server.middlewares.use(routePath, (req, res, next) => {
    if (req.method !== 'POST') return next();
    const chunks = [];
    req.on('data', (chunk) => chunks.push(chunk));
    req.on('end', () => {
      const id = `${Date.now()}_${Math.random().toString(36).slice(2, 8)}`;
      const inPath = path.join(os.tmpdir(), `nopitac_in_${id}.webm`);
      const outPath = path.join(os.tmpdir(), `nopitac_out_${id}.mp4`);
      fs.writeFileSync(inPath, Buffer.concat(chunks));
      execFile(
        ffmpegBin,
        [
          '-y',
          '-i', inPath,
          '-c:v', 'libx264',
          '-preset', 'medium',
          '-crf', '16',
          '-pix_fmt', 'yuv420p',
          '-vf', vfFilter,
          '-fps_mode', 'cfr',
          '-r', '60',
          '-movflags', '+faststart',
          '-an',
          outPath
        ],
        (err) => {
          try { fs.unlinkSync(inPath); } catch { }
          if (err || !fs.existsSync(outPath)) {
            try { fs.unlinkSync(outPath); } catch { }
            res.statusCode = 500;
            res.end('Conversion failed');
            return;
          }
          const mp4Buf = fs.readFileSync(outPath);
          try { fs.unlinkSync(outPath); } catch { }
          res.setHeader('Content-Type', 'video/mp4');
          res.setHeader('Content-Length', mp4Buf.length);
          res.end(mp4Buf);
        }
      );
    });
  });
}

function tempMp4ConverterPlugin() {
  const ffmpegBin = fs.existsSync('/opt/homebrew/bin/ffmpeg') ? '/opt/homebrew/bin/ffmpeg' : 'ffmpeg';
  return {
    name: 'nopitac-mp4-converter',
    configureServer(server) {
      registerMp4Route(
        server,
        '/__temp-convert-mp4',
        'pad=ceil(iw/2)*2:ceil(ih/2)*2,setsar=1',
        ffmpegBin
      );
      registerMp4Route(
        server,
        '/__photoframe-convert-mp4',
        'scale=1080:1080:force_original_aspect_ratio=decrease,pad=1080:1080:(ow-iw)/2:(oh-ih)/2:color=black,setsar=1',
        ffmpegBin
      );
    }
  };
}

export default defineConfig({
  plugins: [tempMp4ConverterPlugin()],
  build: {
    rollupOptions: {
      input: {
        main: resolve(import.meta.dirname, 'index.html'),
        home: resolve(import.meta.dirname, 'home.html'),
        board: resolve(import.meta.dirname, 'board.html'),
        landing: resolve(import.meta.dirname, 'landing.html'),
        community: resolve(import.meta.dirname, 'community.html'),
        tool: resolve(import.meta.dirname, 'tool.html'),
        photoframe: resolve(import.meta.dirname, 'photoframe/index.html')
      }
    }
  },
  server: {
    port: 5173,
    open: false,
    host: true
  }
});
