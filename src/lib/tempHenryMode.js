/**
 * Temporary Henry Who Mode utilities:
 *  - Strips descriptions, photos, and links so the center circle shows only name, birthplace, and birth year
 *  - Normalizes verified birthplace & birth year metadata for Henry Who's designers
 *  - Enables keyboard shortcut recording (press 1 to start, 2 to stop & export MP4)
 */

const ACCURATE_TEMP_DESIGNERS = {
  'jon contino': { place: 'new york', year: '1983' },
  'paula scher': { place: 'washington dc', year: '1948' },
  'david carson': { place: 'corpus christi', year: '1955' },
  'stefan sagmeister': { place: 'bregenz', year: '1962' },
  'jessica walsh': { place: 'new york', year: '1986' },
  'neville brody': { place: 'london', year: '1957' },
  'alan fletcher': { place: 'nairobi', year: '1931' },
  'peter saville': { place: 'manchester', year: '1955' },
  'milton glaser': { place: 'new york', year: '1929' },
  'massimo vignelli': { place: 'milan', year: '1931' },
  'april greiman': { place: 'new york', year: '1948' },
  'susan kare': { place: 'ithaca', year: '1954' },
  'tibor kalman': { place: 'budapest', year: '1949' },
  'irma boom': { place: 'lochem', year: '1960' },
  'michael bierut': { place: 'cleveland', year: '1957' },
  'jonathan barnbrook': { place: 'luton', year: '1966' },
  'yugo nakamura': { place: 'nara', year: '1970' },
  'eiko ishioka': { place: 'tokyo', year: '1938' },
  'yuta eunho le': { place: 'seoul', year: '1989' },
  'karel martens': { place: 'mook', year: '1939' },
  'otl aich': { place: 'ulm', year: '1922' },
  'otl aicher': { place: 'ulm', year: '1922' }
};

function cleanBirthYear(year) {
  return String(year || '')
    .replace(/\s*-\s*$/, '')
    .trim();
}

export function applyTempHenryWhoData(concentricCircles) {
  if (!concentricCircles) return;
  concentricCircles.noDescriptionMode = true;

  if (concentricCircles.people instanceof Map) {
    for (const [id, person] of concentricCircles.people.entries()) {
      const key = String(person.fullName || id || '').trim().toLowerCase();
      const verified = ACCURATE_TEMP_DESIGNERS[key];
      if (verified) {
        person.place = verified.place;
        person.year = verified.year;
      } else {
        person.place = String(person.place || '').trim().toLowerCase();
        person.year = cleanBirthYear(person.year);
      }
      person.description = '';
      person.links = '';
      person.photo = null;
    }
  }

  if (concentricCircles.selectedPersonId) {
    concentricCircles.selectPerson(concentricCircles.selectedPersonId);
  }
}

export function initTempRecorder() {
  if (window.__nopitacTempRecorderBound) return;
  window.__nopitacTempRecorderBound = true;

  let isRecording = false;
  let mediaRecorder = null;
  let mediaStream = null;
  let recordedChunks = [];

  async function startTempRecording() {
    if (isRecording || !navigator.mediaDevices?.getDisplayMedia) return;
    try {
      mediaStream = await navigator.mediaDevices.getDisplayMedia({
        video: {
          displaySurface: 'browser',
          frameRate: 60
        },
        audio: false,
        preferCurrentTab: true
      });

      const mimeTypes = [
        'video/webm;codecs=vp9',
        'video/webm;codecs=vp8',
        'video/webm'
      ];
      const mimeType = mimeTypes.find((t) => MediaRecorder.isTypeSupported(t)) || '';
      recordedChunks = [];
      mediaRecorder = new MediaRecorder(
        mediaStream,
        mimeType ? { mimeType, videoBitsPerSecond: 16_000_000 } : undefined
      );

      mediaRecorder.ondataavailable = (ev) => {
        if (ev.data && ev.data.size > 0) recordedChunks.push(ev.data);
      };

      mediaRecorder.onstop = async () => {
        const finalMime = mediaRecorder?.mimeType || mimeType || 'video/webm';
        const blob = new Blob(recordedChunks, { type: finalMime });
        recordedChunks = [];
        if (mediaStream) {
          mediaStream.getTracks().forEach((t) => t.stop());
          mediaStream = null;
        }
        isRecording = false;
        if (!blob.size) return;

        try {
          const res = await fetch('/__temp-convert-mp4', {
            method: 'POST',
            headers: { 'Content-Type': finalMime },
            body: blob
          });
          if (!res.ok) throw new Error('MP4 conversion failed');
          const mp4Blob = await res.blob();
          const url = URL.createObjectURL(mp4Blob);
          const stamp = new Date().toISOString().replace(/[:.]/g, '-');
          const a = document.createElement('a');
          a.href = url;
          a.download = `henry-who-nopitac-${stamp}.mp4`;
          document.body.appendChild(a);
          a.click();
          document.body.removeChild(a);
          setTimeout(() => URL.revokeObjectURL(url), 5000);
        } catch (err) {
          console.error('Temp recording export failed:', err);
        }
      };

      const videoTrack = mediaStream.getVideoTracks()[0];
      if (videoTrack) {
        videoTrack.onended = () => {
          if (isRecording && mediaRecorder?.state !== 'inactive') {
            mediaRecorder.stop();
          }
        };
      }

      isRecording = true;
      mediaRecorder.start(250);
    } catch (err) {
      isRecording = false;
      if (mediaStream) {
        mediaStream.getTracks().forEach((t) => t.stop());
        mediaStream = null;
      }
      console.warn('Temp recording canceled or failed:', err);
    }
  }

  function stopTempRecording() {
    if (!isRecording || !mediaRecorder) return;
    if (mediaRecorder.state !== 'inactive') {
      mediaRecorder.stop();
    }
  }

  window.addEventListener('keydown', (e) => {
    if (e.repeat) return;
    const tag = (e.target?.tagName || '').toLowerCase();
    if (tag === 'input' || tag === 'textarea') return;
    if (e.key === '1') {
      startTempRecording();
    } else if (e.key === '2') {
      stopTempRecording();
    }
  });
}
