# /opt/smartclass/src/face_enhance.py
"""
face_enhance.py - Advanced illumination normalization
SmartClass Attendance v2.0 - Edge Node

Implements Retinex algorithms (SSR, MSR, MSRCR) to handle extreme
shadows, backlighting, and uneven facial illumination, recovering
details natively for deep model processing.
"""

import cv2
import numpy as np

def single_scale_retinex(img: np.ndarray, sigma: float) -> np.ndarray:
    """Single Scale Retinex. Returns float64 pseudo-image (needs scaling)."""
    retinex = np.log10(img) - np.log10(cv2.GaussianBlur(img, (0, 0), sigma))
    return retinex

def multi_scale_retinex(img: np.ndarray, sigma_list: list[float]) -> np.ndarray:
    """Multi-Scale Retinex."""
    retinex = np.zeros_like(img, dtype=np.float64)
    for sigma in sigma_list:
        retinex += single_scale_retinex(img, sigma)
    retinex = retinex / len(sigma_list)
    return retinex

def color_restoration(img: np.ndarray, alpha: float=125, beta: float=46) -> np.ndarray:
    """Color restoration for MSRCR."""
    img_sum = np.sum(img, axis=2, keepdims=True)
    color_restoration_val = beta * (np.log10(alpha * img) - np.log10(img_sum))
    return color_restoration_val

def msrcr(img: np.ndarray, sigma_list: list[float], G: float=5.0, b: float=25.0, alpha: float=125.0, beta: float=46.0) -> np.ndarray:
    """
    Multi-Scale Retinex with Color Restoration (MSRCR)
    """
    img = np.float64(img) + 1.0 # Add 1 to avoid log(0)
    
    img_msr = multi_scale_retinex(img, sigma_list)
    img_color = color_restoration(img, alpha, beta)
    img_msrcr = G * (img_msr * img_color + b)
    
    return img_msrcr

def simplest_color_balance(img: np.ndarray, low_clip: float, high_clip: float) -> np.ndarray:
    """Clip limits to normalize Retinex output to valid pixel domain."""    
    total = img.shape[0] * img.shape[1]
    for i in range(img.shape[2]):
        unique, counts = np.unique(img[:, :, i], return_counts=True)
        if unique.size == 0:
            continue

        low_val = float(unique[0])
        high_val = float(unique[-1])
        current = 0
        for u, c in zip(unique, counts):
            if float(current) / total < low_clip:
                low_val = u
            if float(current) / total < (1 - high_clip):
                high_val = u
            current += c
            
        img[:, :, i] = np.maximum(np.minimum(img[:, :, i], high_val), low_val)
        img[:, :, i] = (img[:, :, i] - low_val) * (255.0 / (high_val - low_val + 1e-6))
        
    return img

def apply_retinex_to_face(crop: np.ndarray) -> np.ndarray:
    """
    Applies MSRCR dynamically if extreme lighting conditions are detected.
    Safe for passing to ArcFace/MobileFaceNet.
    
    crop: RGB or BGR float32/uint8 image (112x112 or similar)
    """
    if crop is None or crop.size == 0:
        return crop

    if crop.dtype == np.float32 or crop.dtype == np.float64:
        if crop.max() <= 1.0:
            crop_uint8 = (crop * 255).clip(0, 255).astype(np.uint8)
        else:
            crop_uint8 = crop.clip(0, 255).astype(np.uint8)
    else:
        crop_uint8 = crop.copy()

    # Calculate overall brightness to determine if Retinex is needed
    gray = cv2.cvtColor(crop_uint8, cv2.COLOR_BGR2GRAY)
    mean_val = float(gray.mean())
    
    # If face is extremely properly lit, maybe skip or just use CLAHE
    # But User requested lighting enhancements. Let's use MSR specifically on faces.
    
    # Sigma scales
    sigma_list = [15, 80, 250]
    
    img_msrcr = msrcr(crop_uint8, sigma_list, G=5.0, b=25.0, alpha=125.0, beta=46.0)
    img_final = simplest_color_balance(img_msrcr, 0.01, 0.01)
    
    img_final = img_final.clip(0, 255).astype(np.uint8)
    
    # Mix MSR and CLAHE for best results (preserving texture while brightening shadows)
    # CLAHE
    lab = cv2.cvtColor(crop_uint8, cv2.COLOR_BGR2LAB)
    l, a, b = cv2.split(lab)
    clahe = cv2.createCLAHE(clipLimit=2.0, tileGridSize=(4, 4))
    l = clahe.apply(l)
    clahe_bgr = cv2.cvtColor(cv2.merge([l, a, b]), cv2.COLOR_LAB2BGR)
    
    # Only aggressively blend MSR if face is dark (<80) or highly contrasted
    if mean_val < 60:
        # Heavily shadow/dark -> 70% MSR, 30% CLAHE
        blended = cv2.addWeighted(img_final, 0.7, clahe_bgr, 0.3, 0)
    else:
        # Normal -> 30% MSR, 70% CLAHE
        blended = cv2.addWeighted(img_final, 0.3, clahe_bgr, 0.7, 0)
        
    return blended

def enhance_face(crop: np.ndarray) -> np.ndarray:
    """
    Dynamic Enhancement Pipeline (V3).
    Routes faces through specialized enhancement blocks based on 
    image quality, brightness, and contrast.
    """
    if crop is None or crop.size == 0:
        return crop

    if crop.dtype in [np.float32, np.float64]:
        if crop.max() <= 1.0:
            crop = (crop * 255).clip(0, 255).astype(np.uint8)
        else:
            crop = crop.clip(0, 255).astype(np.uint8)

    # Analyze crop
    gray = cv2.cvtColor(crop, cv2.COLOR_BGR2GRAY)
    mean_val = float(gray.mean())
    std_val = float(gray.std())
    h, w = crop.shape[:2]
    
    # 1. Dark or deeply shadowed -> Multi-Scale Retinex with Color Restoration
    if mean_val < 65:
        return apply_retinex_to_face(crop)
        
    # 2. Low Contrast (washed out from ambient glare or distance) -> CLAHE
    if std_val < 40:
        lab = cv2.cvtColor(crop, cv2.COLOR_BGR2LAB)
        l, a, b = cv2.split(lab)
        clahe = cv2.createCLAHE(clipLimit=2.5, tileGridSize=(4, 4))
        l = clahe.apply(l)
        return cv2.cvtColor(cv2.merge([l, a, b]), cv2.COLOR_LAB2BGR)
        
    # 3. Small Face (< 60px context) -> Apply Identity-Preserving Sharpening
    if max(w, h) < 60:
        # Note: In offline/high-end edge, this routes to Real-ESRGAN.
        # Fallback to Laplacian sharpening for real-time inference constraints.
        kernel = np.array([[0, -0.5, 0], 
                           [-0.5, 3, -0.5], 
                           [0, -0.5, 0]])
        return cv2.filter2D(crop, -1, kernel)
        
    # 4. Optimal Face Quality -> Keep original to avoid hallucinating noise
    return crop.copy()
