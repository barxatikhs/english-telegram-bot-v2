# english_audio_to_text.py
import whisper
import os

def transcribe_english_audio(audio_path, model_size="base"):
    """
    Распознает английское аудио и возвращает текст
    """
    print(f"🔄 Загружаю модель '{model_size}'...")
    model = whisper.load_model(model_size)
    
    print(f"🎧 Распознаю английское аудио...")
    # ТОЛЬКО английский язык
    result = model.transcribe(audio_path, language='en', fp16=False)
    
    return result

def main():
    print("=" * 50)
    print("🇬🇧 WHISPER - ENGLISH AUDIO TRANSCRIPTION")
    print("=" * 50)
    
    # Ввод пути к файлу
    audio_path = input("Enter path to English audio file: ").strip().strip('"')
    
    # Автозамена слешей для Windows
    audio_path = audio_path.replace('\\', '/')
    
    if not os.path.exists(audio_path):
        print(f"❌ File not found: {audio_path}")
        print(f"💡 Current directory: {os.getcwd()}")
        return
    
    file_size = os.path.getsize(audio_path) / 1024  # KB
    print(f"📁 File: {os.path.basename(audio_path)} ({file_size:.1f} KB)")
    
    # Выбор модели
    print("\n🤖 Choose model size:")
    print("1. base (fast, decent quality)")
    print("2. small (better quality)")
    print("3. medium (high quality - recommended)")
    
    model_choice = input("Choice (1-3, default 1): ").strip()
    model_size = {'1': 'base', '2': 'small', '3': 'medium'}.get(model_choice, 'base')
    
    try:
        # Распознавание
        result = transcribe_english_audio(audio_path, model_size)
        
        print("\n" + "=" * 60)
        print("📝 TRANSCRIPTION RESULT:")
        print("=" * 60)
        print(result["text"])
        print("=" * 60)
        
        # Статистика
        print(f"\n📊 Statistics:")
        print(f"- Detected language: {result.get('language', 'English')}")
        print(f"- Audio duration: {result.get('duration', 0):.1f} seconds")
        print(f"- Words: {len(result['text'].split())}")
        
        # Сохранение
        save = input("\n💾 Save to file? (yes/no): ").lower()
        if save in ['yes', 'y', 'да', 'д']:
            base_name = os.path.splitext(os.path.basename(audio_path))[0]
            output_path = f"{base_name}_transcription.txt"
            
            with open(output_path, 'w', encoding='utf-8') as f:
                f.write(result["text"])
            
            print(f"✅ Text saved to: {output_path}")
            print(f"📂 Full path: {os.path.abspath(output_path)}")
        
        # Дополнительно: показать по сегментам
        show_segments = input("\n🔍 Show segments with timestamps? (yes/no): ").lower()
        if show_segments in ['yes', 'y', 'да', 'д']:
            print("\n" + "=" * 60)
            print("⏱️  SEGMENTS WITH TIMESTAMPS:")
            print("=" * 60)
            for i, segment in enumerate(result['segments']):
                start = segment['start']
                text = segment['text'].strip()
                print(f"[{i+1:02d}] {start:6.1f}s: {text}")
    
    except Exception as e:
        print(f"❌ Error: {e}")
        import traceback
        traceback.print_exc()

if __name__ == "__main__":
    main()