() => {
    if (window.__audioVisualizerInit) return;
    window.__audioVisualizerInit = true;

    function getAudioContext() {
        if (!window.__audioVisCtx) {
            const AudioContextClass =
                window.AudioContext || window.webkitAudioContext;
            window.__audioVisCtx = new AudioContextClass();
        }
        return window.__audioVisCtx;
    }

    // Browsers refuse to let an AudioContext actually produce sound until a
    // real user gesture unlocks it. Listening globally (rather than only
    // reacting to the form submit) means whichever gesture happens first -
    // typing the URL, pressing Enter, clicking anywhere - unlocks audio as
    // early as possible.
    function unlock() {
        const ctx = getAudioContext();
        if (ctx.state !== "running") ctx.resume().catch(() => {});
    }
    ["pointerdown", "keydown", "touchstart"].forEach((evt) => {
        document.addEventListener(evt, unlock, { passive: true });
    });

    // Traces a smooth curve through a series of (xs[i], ys[i]) points by
    // running quadratic-curve segments through each midpoint, turning a
    // jagged per-bin profile into a flowing "mountain range" silhouette.
    // Assumes an open path has already been started (via beginPath); the
    // caller is responsible for closing/filling/stroking afterwards.
    function tracePath(ctx, xs, ys, n) {
        ctx.moveTo(xs[0], ys[0]);
        for (let i = 1; i < n - 1; i++) {
            const xc = (xs[i] + xs[i + 1]) / 2;
            const yc = (ys[i] + ys[i + 1]) / 2;
            ctx.quadraticCurveTo(xs[i], ys[i], xc, yc);
        }
        ctx.quadraticCurveTo(xs[n - 2], ys[n - 2], xs[n - 1], ys[n - 1]);
    }

    // Strength of the logarithmic suppression applied to amplitudes below.
    // Larger values suppress the top of the range more aggressively; the
    // curve's slope at v = 0 is always 1, so small amplitudes are barely
    // affected regardless of this constant.
    const LOG_SUPPRESS_K = 0.8;

    // Logarithmic compression used purely for display purposes: quiet bins
    // (small v) pass through almost unchanged, while loud bins (v close to
    // 1) get pulled down noticeably. Bass frequencies tend to slam into the
    // ceiling far more often than the rest of the spectrum, so without this
    // their peaks visually dominate; this softens that without touching
    // the underlying analyser data.
    function compressAmplitude(v) {
        return Math.log1p(LOG_SUPPRESS_K * v) / LOG_SUPPRESS_K;
    }

    function wire(audio, canvas) {
        if (audio.dataset.visWired) return;
        audio.dataset.visWired = "1";

        const canvasCtx = canvas.getContext("2d");

        function attach() {
            if (audio.dataset.visAttached) return;
            audio.dataset.visAttached = "1";
            try {
                const audioCtx = getAudioContext();
                const source = audioCtx.createMediaElementSource(audio);
                const analyser = audioCtx.createAnalyser();
                analyser.fftSize = 512;
                analyser.smoothingTimeConstant = 0.7;
                source.connect(analyser);
                analyser.connect(audioCtx.destination);

                const bufferLength = analyser.frequencyBinCount;
                const dataArray = new Uint8Array(bufferLength);

                // Reused every frame instead of allocating fresh arrays, to
                // keep the smoothed-curve drawing cheap.
                //
                // A handful of dummy "padding" points are prepended before
                // the real frequency bins (at flat, silent amplitude) so
                // the top/peak curves have somewhere to start from at
                // x = 0, letting their stroked lines visually extend into
                // the left-hand offset margin instead of cutting off
                // abruptly where the real spectrum data begins.
                const padCount = 12;
                const totalPoints = bufferLength + padCount;
                const vArr = new Float32Array(totalPoints);
                const xs = new Float32Array(totalPoints);
                const topYs = new Float32Array(totalPoints);
                const botYs = new Float32Array(totalPoints);
                const peakYs = new Float32Array(totalPoints);

                // Peak-hold state, one slot per bin: the held peak level
                // (0-1), and how many frames it's been sitting there. Peaks
                // snap up instantly, pause briefly, then fall back down -
                // the classic hardware EQ meter look. Rendered as a smooth
                // glowing envelope line that hovers above the spectrum and
                // sinks back down to meet it after a transient passes.
                const peakHold = new Float32Array(bufferLength);
                const peakHoldFrames = new Uint16Array(bufferLength);
                const peakHoldTime = 10; // frames to hold before falling
                const peakFallSpeed = 0.03; // level lost per frame once falling

                const targetFps = 30;
                const minFrameInterval = 1000 / targetFps;
                let lastDrawTime = 0;

                let hue = Math.floor(Math.random() * 360);
                let hueIndex = 0;

                // Number of low-frequency bins treated as "bass" for the
                // peak-hold pulse below. At fftSize 512 each bin spans
                // roughly sampleRate/512 Hz, so the first handful of bins
                // cover sub-bass through bass (~kick drum/bassline range).
                const bassBinCount = Math.max(
                    1,
                    Math.round(bufferLength * 0.04),
                );
                // Smoothed bass envelope driving the peak-hold pulse: snaps
                // up instantly on a hit, then eases back down so the pulse
                // reads as a punch rather than a flicker.
                let bassPulse = 0;
                const bassPulseDecay = 1;

                function draw(now) {
                    if (!document.body.contains(audio)) return;
                    requestAnimationFrame(draw);

                    if (now - lastDrawTime < minFrameInterval) return;
                    lastDrawTime = now;
                    hueIndex++;
                    if (hueIndex === targetFps) {
                        // Change hue once every second
                        hue = (hue + 1) % 360;
                        hueIndex = 0;
                    }
                    canvas.width = canvas.clientWidth;
                    canvas.height = canvas.clientHeight;

                    const width = canvas.width;
                    const height = canvas.height;
                    const baseline = height / 1.5;
                    // Shift the whole spectrum right so the lowest
                    // frequency starts 13% of the way across the canvas,
                    // rather than flush with the left edge.
                    const spectrumOffset = width * 0.13;
                    const slotWidth = (width - spectrumOffset) / bufferLength;

                    analyser.getByteFrequencyData(dataArray);

                    // Average the bottom slice of bins to get a single
                    // "how hard is the bass hitting right now" reading, then
                    // run it through a fast-attack/slow-release envelope so
                    // the peak-hold line can pulse with kicks/bass hits
                    // instead of jittering every frame.
                    let bassSum = 0;
                    for (let i = 0; i < bassBinCount; i++) {
                        bassSum += dataArray[i] / 255;
                    }
                    const bassLevel = compressAmplitude(bassSum / bassBinCount);
                    bassPulse =
                        bassLevel > bassPulse
                            ? bassLevel
                            : bassPulse * bassPulseDecay;

                    canvasCtx.clearRect(0, 0, width, height);

                    // Flat, silent padding across the empty offset margin
                    // so the curves below have somewhere to start from at
                    // the left edge.
                    for (let j = 0; j < padCount; j++) {
                        vArr[j] = 0;
                        xs[j] = (j / padCount) * spectrumOffset;
                        topYs[j] = baseline;
                        botYs[j] = baseline;
                        peakYs[j] = baseline;
                    }

                    for (let i = 0; i < bufferLength; i++) {
                        const k = padCount + i;
                        const v = compressAmplitude(dataArray[i] / 255);
                        vArr[k] = v;
                        xs[k] = spectrumOffset + (i + 0.5) * slotWidth;
                        topYs[k] = baseline - (v * height) / 4;
                        botYs[k] = baseline + ((v * height) / 4) * 0.7;

                        if (v >= peakHold[i]) {
                            peakHold[i] = v;
                            peakHoldFrames[i] = 0;
                        } else {
                            peakHoldFrames[i]++;
                            if (peakHoldFrames[i] > peakHoldTime) {
                                peakHold[i] = Math.max(
                                    0,
                                    peakHold[i] - peakFallSpeed,
                                );
                            }
                        }
                        peakYs[k] = baseline - (peakHold[i] * height) / 4;
                    }

                    // Gradients recolor the curves along the x-axis using
                    // each bin's own amplitude, so brightness still tracks
                    // the music the way individual bars used to.
                    const topGradient = canvasCtx.createLinearGradient(
                        0,
                        0,
                        width,
                        0,
                    );
                    const botGradient = canvasCtx.createLinearGradient(
                        0,
                        0,
                        width,
                        0,
                    );
                    const glowGradient = canvasCtx.createLinearGradient(
                        0,
                        0,
                        width,
                        0,
                    );
                    for (let k = 0; k < totalPoints; k++) {
                        const v = vArr[k];
                        const t = xs[k] / width;
                        // Instead of pushing amplitude into lightness, bend
                        // the hue itself toward its complement (180° away)
                        // as bins get louder - quiet bins stay the current
                        // cycling hue, loud bins read as its immediate
                        // contrast color.
                        const binHue = (hue + v * 180) % 360;
                        topGradient.addColorStop(
                            t,
                            `hsl(${binHue}, 100%, 50%)`,
                        );
                        botGradient.addColorStop(t, `hsl(${binHue}, 80%, 20%)`);
                        glowGradient.addColorStop(
                            t,
                            `rgba(255, 255, 255, ${0.15 + v * 0.75})`,
                        );
                    }

                    // Filled mountain silhouette for the main spectrum.
                    canvasCtx.beginPath();
                    tracePath(canvasCtx, xs, topYs, totalPoints);
                    canvasCtx.lineTo(xs[totalPoints - 1], baseline);
                    canvasCtx.lineTo(xs[0], baseline);
                    canvasCtx.closePath();
                    canvasCtx.fillStyle = topGradient;
                    canvasCtx.fill();

                    // Glowing rim light along the top edge, brighter where
                    // amplitude is higher.
                    canvasCtx.save();
                    canvasCtx.beginPath();
                    tracePath(canvasCtx, xs, topYs, totalPoints);
                    canvasCtx.shadowColor = "rgba(255, 255, 255, 0.8)";
                    canvasCtx.shadowBlur = 8;
                    canvasCtx.strokeStyle = glowGradient;
                    canvasCtx.lineWidth = 1.5;
                    canvasCtx.stroke();
                    canvasCtx.restore();

                    // Reflection below the baseline.
                    canvasCtx.beginPath();
                    tracePath(canvasCtx, xs, botYs, totalPoints);
                    canvasCtx.lineTo(xs[totalPoints - 1], baseline);
                    canvasCtx.lineTo(xs[0], baseline);
                    canvasCtx.closePath();
                    canvasCtx.fillStyle = botGradient;
                    canvasCtx.fill();

                    // Peak-hold envelope: a smooth glowing line tracing the
                    // recent maximum across the spectrum. It rides right on
                    // top of the mountain while levels are rising, then
                    // visibly separates and sinks back down as peaks decay.
                    canvasCtx.save();
                    canvasCtx.beginPath();
                    tracePath(canvasCtx, xs, peakYs, totalPoints);
                    const pulseLightness = 85 + bassPulse * 15;
                    canvasCtx.shadowColor = `hsl(${hue}, 100%, ${pulseLightness}%)`;
                    canvasCtx.shadowBlur = 6 + bassPulse * 18;
                    canvasCtx.strokeStyle = `hsl(${hue}, 100%, ${pulseLightness}%)`;
                    canvasCtx.lineWidth = 1.5 + bassPulse * 3;
                    canvasCtx.stroke();
                    canvasCtx.restore();
                }
                draw();
            } catch (e) {
                console.warn("Audio visualizer unavailable:", e);
            }
        }

        const audioCtx = getAudioContext();
        if (audioCtx.state === "running") {
            attach();
        } else {
            audioCtx.onstatechange = () => {
                if (audioCtx.state === "running") attach();
            };
            unlock();
        }
    }

    function scan() {
        // The canvas lives in a persistent background layer that's always
        // present, independent of whatever's currently rendered inside
        // `#audio-player`, so each half is looked up separately.
        const canvas = document.querySelector("#audio-visualizer");
        const audio = document.querySelector("#audio-player audio");
        if (audio && canvas) wire(audio, canvas);
    }

    const observer = new MutationObserver(scan);
    observer.observe(document.body, { childList: true, subtree: true });
    scan();
};
