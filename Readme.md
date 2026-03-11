# Video Segmentation and AI Transcription Pipeline

This repository provides a modular pipeline for high-precision video clip extraction, automated transcription using WhisperX, and data conversion for research and production workflows.

## System Architecture

The project is structured to handle data in three distinct phases:
1. Extraction: Lossless or GPU-accelerated video clipping via FFmpeg.
2. Transcription: AI-driven speech-to-text with speaker diarization.
3. Conversion: Transformation of raw JSON model outputs into structured Excel and SRT formats.



## Prerequisites

- Python 3.10+
- FFmpeg (installed via Conda or System Path)
- NVIDIA GPU with CUDA 11.8 support (Recommended for transcription)

## Installation

### Environment Setup
It is recommended to use a virtual environment to manage dependencies:

# Using Conda
conda create -n video_pipeline python=3.10 -y
conda activate video_pipeline
conda install -c conda-forge ffmpeg -y

### Dependencies
Install the required Python packages:

pip install -r requirements.txt

## Usage Instructions

### 1. Clip Extraction
Ensure your source videos are in the /videos directory and your metadata is in movieclips.xlsx.
python clips_extraction.py

### 2. Transcription
Generate transcripts with speaker detection. This script requires a Hugging Face token in a .env file for diarization models.
python clips_transcription.py --model small --update-excel

### 3. Data Conversion
To export the results to Excel or Subtitles:

# Generate a consolidated Excel report
python json_to_excel.py transcripts/ --merge -o project_results.xlsx

# Generate SRT files
python json_to_srt.py transcripts/

## Configuration
Create a .env file in the root directory:
HF_TOKEN=your_hugging_face_token_here