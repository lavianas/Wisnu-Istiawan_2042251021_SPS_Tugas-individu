use std::{env, fs, process};

fn median(xs: &[f64]) -> f64 {
    if xs.is_empty() { return 0.0; }
    let mut v = xs.to_vec();
    v.sort_by(|a, b| a.total_cmp(b));
    let m = v.len() / 2;
    if v.len() % 2 == 0 { (v[m - 1] + v[m]) / 2.0 } else { v[m] }
}

fn read_values(path: &str) -> Result<Vec<f64>, String> {
    let txt = fs::read_to_string(path).map_err(|e| e.to_string())?;
    let out: Vec<f64> = txt.lines().filter_map(|line| line.trim().parse::<f64>().ok())
        .filter(|x| x.is_finite()).collect();
    if out.is_empty() { return Err("Tidak ada nilai numerik hingga yang dapat diproses".into()); }
    Ok(out)
}

fn moving_average(x: &[f64], width: usize) -> Vec<f64> {
    let w = width.max(1);
    (0..x.len()).map(|i| {
        let a = i.saturating_sub(w / 2);
        let b = (i + (w + 1) / 2).min(x.len());
        x[a..b].iter().sum::<f64>() / (b - a) as f64
    }).collect()
}

fn median_filter(x: &[f64], half: usize) -> Vec<f64> {
    let h = half.max(1);
    (0..x.len()).map(|i| median(&x[i.saturating_sub(h)..(i + h + 1).min(x.len())])).collect()
}

fn gaussian_smooth(x: &[f64], half: usize, sigma: f64) -> Vec<f64> {
    let h = half.max(1).min(250);
    let s = sigma.max(0.1);
    (0..x.len()).map(|i| {
        let a = i.saturating_sub(h); let b = (i + h + 1).min(x.len());
        let mut sum = 0.0; let mut norm = 0.0;
        for j in a..b {
            let d = (j as f64 - i as f64) / s;
            let w = (-0.5 * d * d).exp(); sum += x[j] * w; norm += w;
        }
        sum / norm.max(f64::EPSILON)
    }).collect()
}

fn solve3(mut a: [[f64; 4]; 3]) -> [f64; 3] {
    for i in 0..3 {
        let pivot = a[i][i];
        if pivot.abs() < 1e-12 { return [0.0, 0.0, 0.0]; }
        for j in i..4 { a[i][j] /= pivot; }
        for k in 0..3 { if k != i { let f = a[k][i]; for j in i..4 { a[k][j] -= f * a[i][j]; } } }
    }
    [a[0][3], a[1][3], a[2][3]]
}

fn savgol_smooth(x: &[f64], half: usize) -> Vec<f64> {
    let h = half.max(1).min(250);
    (0..x.len()).map(|i| {
        let a = i.saturating_sub(h); let b = (i + h + 1).min(x.len());
        let mut m = [[0.0; 4]; 3];
        for j in a..b {
            let d = j as f64 - i as f64; let q = [1.0, d, d * d];
            for r in 0..3 { for c in 0..3 { m[r][c] += q[r] * q[c]; } m[r][3] += q[r] * x[j]; }
        }
        solve3(m)[0]
    }).collect()
}

fn butterworth_zero_phase(x: &[f64], cutoff: f64, fs: f64) -> Vec<f64> {
    if x.len() < 3 { return x.to_vec(); }
    let nyquist = fs.max(f64::EPSILON) * 0.5;
    let fc = cutoff.clamp(nyquist * 1e-5, nyquist * 0.999);
    let k = (std::f64::consts::PI * fc / fs.max(f64::EPSILON)).tan();
    let norm = 1.0 / (1.0 + std::f64::consts::SQRT_2 * k + k * k);
    let b0 = k * k * norm; let b1 = 2.0 * b0; let b2 = b0;
    let a1 = 2.0 * (k * k - 1.0) * norm; let a2 = (1.0 - std::f64::consts::SQRT_2 * k + k * k) * norm;
    let filter = |input: &[f64]| -> Vec<f64> {
        let mut out = vec![0.0; input.len()]; let mut x1 = input[0]; let mut x2 = input[0]; let mut y1 = input[0]; let mut y2 = input[0];
        for (i, &v) in input.iter().enumerate() {
            let y = b0 * v + b1 * x1 + b2 * x2 - a1 * y1 - a2 * y2;
            out[i] = y; x2 = x1; x1 = v; y2 = y1; y1 = y;
        }
        out
    };
    let mut forward = filter(x); forward.reverse();
    let mut backward = filter(&forward); backward.reverse(); backward
}

fn hampel(x: &[f64], half: usize, k: f64) -> Vec<f64> {
    if x.len() < 3 { return x.to_vec(); }
    let center = median(x);
    let global_mad = median(&x.iter().map(|v| (v - center).abs()).collect::<Vec<_>>());
    let global_sigma = (1.4826 * global_mad).max(f64::EPSILON);
    let h = half.max(1);
    (0..x.len()).map(|i| {
        let a = i.saturating_sub(h);
        let b = (i + h + 1).min(x.len());
        let local = &x[a..b];
        let m = median(local);
        let mad = median(&local.iter().map(|v| (v - m).abs()).collect::<Vec<_>>());
        let sigma = (1.4826 * mad).max(global_sigma * 0.05).max(f64::EPSILON);
        if (x[i] - m).abs() > k.max(0.5) * sigma { m } else { x[i] }
    }).collect()
}

fn detrend(x: &[f64]) -> Vec<f64> {
    let n = x.len() as f64;
    if x.len() < 2 { return x.to_vec(); }
    let sx = (0..x.len()).map(|i| i as f64).sum::<f64>();
    let sy = x.iter().sum::<f64>();
    let sxx = (0..x.len()).map(|i| (i as f64).powi(2)).sum::<f64>();
    let sxy = x.iter().enumerate().map(|(i, y)| i as f64 * y).sum::<f64>();
    let den = n * sxx - sx * sx;
    let slope = if den.abs() < 1e-12 { 0.0 } else { (n * sxy - sx * sy) / den };
    let intercept = (sy - slope * sx) / n;
    x.iter().enumerate().map(|(i, y)| y - (intercept + slope * i as f64)).collect()
}

fn fft_spectrum(x: &[f64], sample_rate: f64) -> Vec<(f64, f64)> {
    let n = x.len().next_power_of_two().max(2);
    let mut re = vec![0.0; n];
    let mut im = vec![0.0; n];
    for (i, v) in x.iter().enumerate() { re[i] = *v; }
    let mut j = 0usize;
    for i in 1..n {
        let mut bit = n >> 1;
        while j & bit != 0 { j ^= bit; bit >>= 1; }
        j ^= bit;
        if i < j { re.swap(i, j); im.swap(i, j); }
    }
    let mut len = 2;
    while len <= n {
        let angle = -2.0 * std::f64::consts::PI / len as f64;
        let wlen_re = angle.cos(); let wlen_im = angle.sin();
        for i in (0..n).step_by(len) {
            let (mut wr, mut wi) = (1.0, 0.0);
            for k in 0..len / 2 {
                let u_re = re[i + k]; let u_im = im[i + k];
                let v_re = re[i + k + len / 2] * wr - im[i + k + len / 2] * wi;
                let v_im = re[i + k + len / 2] * wi + im[i + k + len / 2] * wr;
                re[i + k] = u_re + v_re; im[i + k] = u_im + v_im;
                re[i + k + len / 2] = u_re - v_re; im[i + k + len / 2] = u_im - v_im;
                (wr, wi) = (wr * wlen_re - wi * wlen_im, wr * wlen_im + wi * wlen_re);
            }
        }
        len *= 2;
    }
    let fs = sample_rate.max(f64::EPSILON);
    (0..=n / 2).map(|i| {
        let amp = (re[i].hypot(im[i]) / n as f64) * if i == 0 || i == n / 2 { 1.0 } else { 2.0 };
        (i as f64 * fs / n as f64, amp)
    }).collect()
}

fn welch_spectrum(x: &[f64], sample_rate: f64, requested: usize) -> Vec<(f64, f64)> {
    let seg = requested.max(8).min(x.len()).next_power_of_two().min(x.len().next_power_of_two());
    let hop = (seg / 2).max(1);
    let mut acc = vec![0.0; seg / 2 + 1]; let mut count = 0usize;
    let starts: Vec<usize> = if x.len() <= seg { vec![0] } else { (0..=x.len() - seg).step_by(hop).collect() };
    for start in starts {
        let end = (start + seg).min(x.len()); let len = end - start;
        let mean = x[start..end].iter().sum::<f64>() / len as f64;
        let windowed: Vec<f64> = x[start..end].iter().enumerate().map(|(i, v)| {
            let w = if len < 2 { 1.0 } else { 0.5 - 0.5 * (2.0 * std::f64::consts::PI * i as f64 / (len - 1) as f64).cos() };
            (v - mean) * w
        }).collect();
        for (k, (_, amp)) in fft_spectrum(&windowed, sample_rate).iter().enumerate().take(acc.len()) { acc[k] += amp * amp; }
        count += 1;
    }
    let fs = sample_rate.max(f64::EPSILON);
    acc.into_iter().enumerate().map(|(k, p)| (k as f64 * fs / seg as f64, p / count.max(1) as f64)).collect()
}

fn run() -> Result<(), String> {
    let a: Vec<String> = env::args().collect();
    if a.len() < 4 {
        return Err("Pakai: signal_core <operasi> <input.txt> <output.txt> [window] [parameter] [sample_rate]".into());
    }
    let op = &a[1]; let input = &a[2]; let output = &a[3];
    let window = a.get(4).and_then(|v| v.parse::<usize>().ok()).unwrap_or(7);
    let param = a.get(5).and_then(|v| v.parse::<f64>().ok()).unwrap_or(3.0);
    let fs = a.get(6).and_then(|v| v.parse::<f64>().ok()).unwrap_or(1.0);
    let x = read_values(input)?;
    let result: Vec<(f64, f64)> = match op.as_str() {
        "hampel" => hampel(&x, window, param).into_iter().enumerate().map(|(i, v)| (i as f64, v)).collect(),
        "moving_average" => moving_average(&x, window).into_iter().enumerate().map(|(i, v)| (i as f64, v)).collect(),
        "median_filter" => median_filter(&x, window).into_iter().enumerate().map(|(i, v)| (i as f64, v)).collect(),
        "gaussian" => gaussian_smooth(&x, window, param).into_iter().enumerate().map(|(i, v)| (i as f64, v)).collect(),
        "savgol" => savgol_smooth(&x, window).into_iter().enumerate().map(|(i, v)| (i as f64, v)).collect(),
        "butterworth" => butterworth_zero_phase(&x, param, fs).into_iter().enumerate().map(|(i, v)| (i as f64, v)).collect(),
        "lowpass" => {
            let alpha = param.clamp(0.001, 1.0); let mut last = x[0];
            x.iter().enumerate().map(|(i, v)| { last += alpha * (v - last); (i as f64, last) }).collect()
        }
        "detrend" => detrend(&x).into_iter().enumerate().map(|(i, v)| (i as f64, v)).collect(),
        "normalize" => {
            let mean = x.iter().sum::<f64>() / x.len() as f64;
            let std = (x.iter().map(|v| (v - mean).powi(2)).sum::<f64>() / x.len() as f64).sqrt().max(f64::EPSILON);
            x.iter().enumerate().map(|(i, v)| (i as f64, (v - mean) / std)).collect()
        }
        "differentiate" => x.iter().enumerate().map(|(i, v)| {
            let d = if i == 0 { 0.0 } else { (v - x[i - 1]) / fs.max(f64::EPSILON) };
            (i as f64, d)
        }).collect(),
        "integrate" => {
            let mut acc = 0.0;
            x.iter().enumerate().map(|(i, v)| { if i > 0 { acc += (v + x[i - 1]) * 0.5 / fs.max(f64::EPSILON); } (i as f64, acc) }).collect()
        }
        "rectify" => x.iter().enumerate().map(|(i, v)| (i as f64, v.abs())).collect(),
        "fft" => fft_spectrum(&x, fs),
        "welch" => welch_spectrum(&x, fs, window),
        _ => return Err(format!("Operasi tidak dikenal: {op}")),
    };
    let mut text = String::with_capacity(result.len() * 32);
    for (xv, yv) in result { text.push_str(&format!("{xv:.9}\t{yv:.12}\n")); }
    fs::write(output, text).map_err(|e| e.to_string())?;
    Ok(())
}

fn main() {
    if let Err(e) = run() { eprintln!("signal_core: {e}"); process::exit(2); }
}
