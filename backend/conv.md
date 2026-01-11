  Responses                                               
                                                          
                                                          
  Code    Description    Links                            
                                                          
                                                          
  200                                                     
                                                          
                                                          
  Successful response with answer and sources             
                                                          
                                                          
                                                          
                                                          
                                                          
  Media type                                              
                                                          
                                                          
                                                          
                                                          
                                                          
  application/json                                        
                                                          
                                                          
  Controls Accept header.                                 
                                                          
                                                          
  Example Value                                           
                                                          
                                                          
  Schema                                                  
                                                          
                                                          
  {                                                       
                                                          
                                                          
  "answer": "Based on the retrieved documents, RAG (Retrieval-Augmented Generation) is a technique that enhances                                                              
  LLMs by providing relevant context from a knowledge base.",                                                       
                                                          
  "sources": [                                            
                                                          
                                                          
  "rag_overview.pdf",                                     
                                                          
                                                          
  "vector_databases_guide.pdf"                            
                                                          
                                                          
  ]                                                       
                                                          
                                                          
  }                                                       
                                                          
                                                          
  No links                                                
                                                          
                                                          
  400                                                     
                                                          
                                                          
  Invalid request (e.g., empty question)                  
                                                          
                                                          
                                                          
                                                          
                                                          
  No links                                                
                                                          
                                                          
  422                                                     
                                                          
                                                          
  Validation Error                                        
                                                          
                                                          
                                                          
                                                          
                                                          
  Media type                                              
                                                          
                                                          
                                                          
                                                          
                                                          
  application/json                                        
                                                          
                                                          
  Example Value                                           
                                                          
                                                          
  Schema                                                  
                                                          
                                                          
  {                                                       
                                                          
                                                          
  "detail": [                                             
                                                          
                                                          
  {                                                       
                                                          
                                                          
  "loc": [                                                
                                                          
                                                          
  "string",                                               
                                                          
                                                          
  0                                                       
                                                          
                                                          
  ],                                                      
                                                          
                                                          
  "msg": "string",                                        
                                                          
                                                          
  "type": "string"                                        
                                                          
                                                          
  }                                                       
                                                          
                                                          
  ]                                                       
                                                          
                                                          
  }                                                       
                                                          
                                                          
  No links                                                
                                                          
                                                          
  500                                                     
                                                          
                                                          
  Internal server error during processing                 
                                                          
                                                          
                                                          
                                                          
                                                          
  No links                                                
                                                          
                                                          
  ingestion                                               
                                                          
                                                          
                                                          
                                                          
                                                          
                                                          
                                                          
                                                          
  POST                                                    
                                                          
                                                          
  /api/v1/ingest                                          
                                                          
                                                          
  Ingest Document                                         
                                                          
                                                          
                                                          
                                                          
                                                          
  Ingest a document into the RAG system.                  
                                                          
                                                          
                                                          
                                                          
                                                          
  This endpoint accepts a file upload, processes it through the ingestion pipeline, and stores the resulting chunks                                                           
  in the vector database for later retrieval.             
                                                          
                                                          
                                                          
                                                          
                                                          
  Args: file: The document file to ingest. Supported formats: PDF, TXT, HTML, DOCX                                  
                                                          
                                                          
                                                          
                                                          
  Returns: IngestResponse with success status and ingestion details.                                                
                                                          
                                                          
                                                          
                                                          
  Raises: HTTPException: If there's a server error during ingestion.                                                
                                                          
                                                          
                                                          
                                                          
  Example: curl -X POST http://localhost:8000/api/v1/ingest -F "file=@document.pdf"                                 
                                                          
                                                          
                                                          
                                                          
  Parameters                                              
                                                          
                                                          
  Try it out                                              
                                                          
                                                          
  No parameters                                           
                                                          
                                                          
                                                          
                                                          
                                                          
  Request body                                            
                                                          
                                                          
                                                          
                                                          
                                                          
  multipart/form-data                                     
                                                          
                                                          
  file *                                                  
                                                          
                                                          
  string($binary)                                         
                                                          
                                                          
  Document file to ingest                                 
                                                          
                                                          
                                                          
                                                          
                                                          
  Responses                                               
                                                          
                                                          
  Code    Description    Links                            
                                                          
                                                          
  200                                                     
                                                          
                                                          
  Successful Response                                     
                                                          
                                                          
                                                          
                                                          
                                                          
  Media type                                              
                                                          
                                                          
                                                          
                                                          
                                                          
  application/json                                        
                                                          
                                                          
  Controls Accept header.                                 
                                                          
                                                          
  Example Value                                           
                                                          
                                                          
  Schema                                                  
                                                          
                                                          
  {                                                       
                                                          
                                                          
  "success": true,                                        
                                                          
                                                          
  "message": "string",                                    
                                                          
                                                          
  "document_name": "",                                    
                                                          
                                                          
  "document_id": "",                                      
                                                          
                                                          
  "chunk_count": 0,                                       
                                                          
                                                          
  "metadata": {                                           
                                                          
                                                          
  "additionalProp1": {}                                   
                                                          
                                                          
  },                                                      
                                                          
                                                          
  "error": "string"                                       
                                                          
                                                          
  }                                                       
                                                          
                                                          
  No links                                                
                                                          
                                                          
  422                                                     
                                                          
                                                          
  Validation Error                                        
                                                          
                                                          
                                                          
                                                          
                                                          
  Media type                                              
                                                          
                                                          
                                                          
                                                          
                                                          
  application                                             
                                                          
                                                          
  ⎿  ⧉ Selected 1 lines from phase2.md in Visual Studio Code

● Let's implement Phase 2 with GPT-4o-mini via OpenRouter and your hosted RAG service. I'll create clean, fast, integrated code.

● Read(backend\models\curriculum.py)
  ⎿  Read 1 line

● Read(backend\config\settings.py)
  ⎿  Read 387 lines

● Now I understand the existing structure. Let me create all Phase 2 components. I'll implement them efficiently to minimize latency.

● Write(backend\models\teaching.py)
  ⎿  Wrote 1 lines to backend\models\teaching.py          

     """
     Teaching Models for AI Teacher Phase 2.
     Pydantic models for the Teacher Brain system including:
     - Comprehension levels and results
     - Teaching actions and decisions
     - Lesson plans and progress tracking
     - Session state management
     """

● Read(backend\config\teacher_config.py)
  ⎿  Read 1 line

● Write(backend\config\teacher_config.py)
  ⎿  Wrote 1 lines to backend\config\teacher_config.p     

     """
     Teacher Brain Configuration for AI Teacher Phase     
     2.
     Settings for LLM (OpenRouter), RAG service, and      
     teacher behavior.
     """
     from pydantic_settings import BaseSettings
     from pydantic import Field
     from typing import Literal, Optional
     from functools import lru_cache


● Read(backend\brain\llm_controller.py)
  ⎿  Read 1 line

● Read(backend\brain\system_prompts.py)
  ⎿  Read 1 line

● Now let me create the LLM controller with OpenRouter support and the system prompts.

● Write(backend\brain\llm_controller.py)
  ⎿  Wrote 1 lines to backend\brain\llm_controller.py     
     """
     LLM Controller for AI Teacher Phase 2.
     Handles all LLM interactions via OpenRouter API      
     (GPT-4o-mini).
     Optimized for low latency with streaming and
     caching.
     """
     import asyncio
     import json
     import httpx

● Write(backend\brain\system_prompts.py)
  ⎿  Wrote 1 lines to backend\brain\system_prompts.py     
     """
     System Prompts for AI Teacher Phase 2.
     All prompts used by the Teacher Brain for:
     - Teaching responses
     - Comprehension analysis
     - Decision making
     """
     # Main teaching system prompt

● Read(backend\curriculum\parser.py)
  ⎿  Read 1 line

● Write(backend\curriculum\rag_engine.py)
  ⎿  Wrote 1 lines to backend\curriculum\rag_engine.p     

     """
     RAG Engine for AI Teacher Phase 2.
     Connects to hosted RAG service for curriculum        
     content retrieval.
     URL: https://documentsearch-production-c973.up.r     
     ailway.app
     """
     import httpx
     from typing import Optional, List
     from dataclasses import dataclass

● Now let me create the pedagogy module with all the analysis components.

● Bash(mkdir -p
      "C:\Users\majdz\Music\ai-teacher\backend\pedagogy") 
  ⎿  (No content)

● Write(backend\pedagogy\__init__.py)
  ⎿  Wrote 1 lines to backend\pedagogy\__init__.py        
     """
     Pedagogy module for AI Teacher Phase 2.
     Contains components for:
     - Comprehension analysis
     - Teaching decision making
     - Teaching strategy selection
     """
     from .comprehension_analyzer import
     ComprehensionAnalyzer

● Write(backend\pedagogy\comprehension_analyzer.py)       
  ⎿  Wrote 1 lines to
     backend\pedagogy\comprehension_analyzer.py
     """
     Comprehension Analyzer for AI Teacher Phase 2.       
     Analyzes student responses to determine
     understanding level.
     Uses LLM for deep analysis, with fast heuristics     
     for common cases.
     """
     import re
     from typing import Optional, List
     from models.teaching import (


● Write(backend\pedagogy\decision_engine.py)
  ⎿  Wrote 1 lines to
     backend\pedagogy\decision_engine.py
     """
     Decision Engine for AI Teacher Phase 2.
     Decides what teaching action to take based on:       
     - Student comprehension
     - Lesson state
     - Teaching history
     """
     from typing import Optional, List

● Write(backend\pedagogy\teaching_strategy.py)
  ⎿  Wrote 1 lines to
     backend\pedagogy\teaching_strategy.py
     """
     Teaching Strategy for AI Teacher Phase 2.
     Selects how to deliver content based on:
     - Teaching action
     - Student profile
     - Previous effectiveness
     """
     from typing import Optional

● Read(backend\memory\session_memory.py)
  ⎿  Read 1 line

● Write(backend\memory\session_memory.py)
  ⎿  Wrote 1 lines to backend\memory\session_memory.p     

     """
     Session Memory for AI Teacher Phase 2.
     Tracks the current teaching session state
     including:
     - Conversation history
     - Student model
     - Lesson state
     """
     import time

● Read(backend\curriculum\lesson_tracker.py)
  ⎿  Read 1 line

● Write(backend\curriculum\lesson_tracker.py)
  ⎿  Wrote 1 lines to
     backend\curriculum\lesson_tracker.py
     """
     Lesson Tracker for AI Teacher Phase 2.
     Manages lesson plans and tracks progress through     
     lessons.
     """
     import json
     from typing import Optional, List
     from pathlib import Path
     from models.teaching import (


● Write(backend\brain\teacher_brain.py)
  ⎿  Wrote 1 lines to backend\brain\teacher_brain.py      
     """
     Teacher Brain for AI Teacher Phase 2.
     Main orchestrator that replaces
     ResponseGenerator.
     Provides pedagogically-informed responses using:     
     - LLM for generation (OpenRouter GPT-4o-mini)        
     - RAG for curriculum content
     - Comprehension analysis
     - Teaching decision making
     - Session memory

● Now let me update the module init files and integrate with livekit_bot.py.

● Read(backend\curriculum\__init__.py)
  ⎿  Read 1 line

● Read(backend\memory\__init__.py)
  ⎿  Read 1 line

● Write(backend\curriculum\__init__.py)
  ⎿  Wrote 1 lines to backend\curriculum\__init__.py      
     """
     Curriculum module for AI Teacher Phase 2.
     Contains components for:
     - Lesson tracking
     - RAG-based curriculum retrieval
     """
     from .lesson_tracker import LessonTracker
     from .rag_engine import RAGEngine

● Write(backend\memory\__init__.py)
  ⎿  Wrote 1 lines to backend\memory\__init__.py
     """
     Memory module for AI Teacher Phase 2.
     Contains components for:
     - Session memory management
     - Conversation tracking
     """
     from .session_memory import SessionMemory

● Read(backend\realtime\livekit_bot.py)
  ⎿  Read 60 lines

● Read(backend\realtime\livekit_bot.py)
  ⎿  Read 40 lines

● Now I'll integrate the TeacherBrain by modifying the import and initialization.

● Update(backend\realtime\livekit_bot.py)
  ⎿  Added 1 line
      47   from speech.stt_streamer import
          STTStreamer
      48   from speech.tts_streamer import
          TTSStreamer
      49   from brain.response_generator import
          ResponseGenerator, GeneratedResponse
      50 + from brain.teacher_brain import                
         +TeacherBrain                                    
      51   from utils.logger import get_logger,    
          LatencyTracker, log_latency_report       
      52   from utils.exceptions import
          BotNotReadyError,
          InvalidStateTransitionError
      53

● Update(backend\realtime\livekit_bot.py)
  ⎿  Added 3 lines, removed 2 lines
      151           # Speech-to-Text
      152           self._stt =
           STTStreamer(self._settings.stt)
      153
      154 -         # Response generation                 
      155 -         self._response_generator =            
          -ResponseGenerator()                            
      154 +         # Response generation (Phase          
          +2: TeacherBrain replaces
          +ResponseGenerator)
      155 +         # Uses same interface:
          +generate(transcript) ->
          +GeneratedResponse
      156 +         self._response_generator =            
          +TeacherBrain()                                 
      157
      158           # Text-to-Speech
      159           self._tts =
           TTSStreamer(self._settings.tts)

● Search(pattern: "**/.env*", path: "~\Music\ai-teacher") 
  ⎿  Found 3 files (ctrl+o to expand)

● Read(.env.example)
  ⎿  Read 121 lines

● Read(backend\.env)
  ⎿  Read 31 lines

● Let me add the Phase 2 configuration to the .env file.  

● Update(backend\.env)
  ⎿  Added 24 lines
      28   # Bot
      29   BOT_DEFAULT_NAME=AI Teacher
      30   BOT_INTERRUPTION_THRESHOLD_MS=100
      31 +                                                
      32 + # =====================================        
         +========================================        
      33 + # Phase 2: Teacher Brain Configuration         
      34 + # =====================================        
         +======================================== 
      35 +
      36 + # LLM Configuration (OpenRouter)        
      37 + LLM_PROVIDER=openrouter
      38 + LLM_OPENROUTER_API_KEY=your-openrouter- 
         +api-key-here                                    
      39 + LLM_OPENROUTER_BASE_URL=https://openrou        
         +ter.ai/api/v1                                   
      40 + LLM_MODEL=openai/gpt-4o-mini                   
      41 + LLM_TEMPERATURE=0.7                            
      42 + LLM_MAX_TOKENS=300                             
      43 + LLM_TIMEOUT_S=10.0                             
      44 +                                                
      45 + # RAG Configuration (Hosted Service)           
      46 + RAG_ENABLED=true                               
      47 + RAG_SERVICE_URL=https://documentsearch-        
         +production-c973.up.railway.app                  
      48 + RAG_TIMEOUT_S=5.0                              
      49 +                                                
      50 + # Teacher Behavior                             
      51 + TEACHER_MAX_RETRIES_PER_STEP=3                 
      52 + TEACHER_SILENCE_PROMPT_DELAY_S=8.0             
      53 + TEACHER_MAX_RESPONSE_WORDS=80                  
      54 + TEACHER_MAX_RESPONSE_SENTENCES=3               

● Update(.env.example)
  ⎿  Added 32 lines
      118   # Reconnection settings
      119   BOT_MAX_RECONNECT_ATTEMPTS=3
      120   BOT_RECONNECT_DELAY_MS=1000
      121 +                                               
      122 + #                                             
          +=======================================        
          +======================================         
      123 + # Phase 2: Teacher Brain Configuration        
      124 + #
          +======================================= 
          +======================================  
      125 +
      126 + #
          +---------------------------------------        
          +--------------------------------------         
      127 + # LLM Configuration (OpenRouter for           
          +GPT-4o-mini)                                   
      128 + #                                             
          +---------------------------------------        
          +--------------------------------------         
      129 + LLM_PROVIDER=openrouter                       
      130 + LLM_OPENROUTER_API_KEY=your-openrouter        
          +-api-key                                       
      131 + LLM_OPENROUTER_BASE_URL=https://openro        
          +uter.ai/api/v1                                 
      132 + LLM_MODEL=openai/gpt-4o-mini                  
      133 + LLM_TEMPERATURE=0.7                           
      134 + LLM_MAX_TOKENS=300                            
      135 + LLM_TIMEOUT_S=10.0                            
      136 +                                               
      137 + #                                             
          +---------------------------------------        
          +--------------------------------------         
      138 + # RAG Configuration (Curriculum               
          +Retrieval)                                     
      139 + #                                             
          +---------------------------------------        
          +--------------------------------------         
      140 + RAG_ENABLED=true                              
      141 + RAG_SERVICE_URL=https://documentsearch        
          +-production-c973.up.railway.app                
      142 + RAG_TIMEOUT_S=5.0                             
      143 +                                               
      144 + #                                             
          +---------------------------------------        
          +--------------------------------------         
      145 + # Teacher Behavior Configuration              
      146 + #                                             
          +---------------------------------------        
          +--------------------------------------         
      147 + TEACHER_MAX_RETRIES_PER_STEP=3                
      148 + TEACHER_SILENCE_PROMPT_DELAY_S=8.0            
      149 + TEACHER_MAX_RESPONSE_WORDS=80                 
      150 + TEACHER_MAX_RESPONSE_SENTENCES=3              
      151 + TEACHER_DEFAULT_SUBJECT=General               
      152 + TEACHER_DEFAULT_GRADE_LEVEL=7                 

● Let me update the CLAUDE.md to reflect the Phase 2 integration.

● Read(CLAUDE.md)
  ⎿  Read 146 lines

● Update(CLAUDE.md)
  ⎿  Added 1 line, removed 1 line
       6
       7   AI Teacher Avatar - A real-time
          AI-powered virtual classroom where an AI        
           teacher avatar teaches students through        
           voice interaction. The teacher has a
          realistic face with lip-sync, listens to        
           students, can be interrupted, and
          follows curriculum.
       8
       9 - **Current Phase:** Phase 1 (Audio       
         -Foundation) - Real-time audio pipeline   
         -without avatar or curriculum
         -integration.
       9 + **Current Phase:** Phase 2 (Teacher            
         +Brain) - LLM-powered pedagogy with              
         +curriculum RAG integration.                     
      10
      11   ## Development Commands
      12

● Update(CLAUDE.md)
  ⎿  Added 12 lines, removed 1 line
      75
                 ↓
      76
          InterruptionController ← (if SPEAKING)
      77
                 ↓
      78 -                                                
         -ResponseGenerator                               
      78 +
         +TeacherBrain (Phase 2)
      79 +
         +  │
      80 +                ┌─────────────────────── 
         +──┼─────────────────────────┐                   
      81 +                ↓                               
         +  ↓                         ↓                   
      82 +         ComprehensionAnalyzer                  
         +DecisionEngine    TeachingStrategy              
      83 +                │                               
         +  │                         │                   
      84 +                └───────────────────────        
         +──┼─────────────────────────┘                   
      85 +                                                
         +  ↓                                             
      86 +                                                
         +┌──────────┴──────────┐                         
      87 +                               ↓                
         +             ↓                                  
      88 +                          LLMController         
         +        RAGEngine                               
      89 +                       (OpenRouter              
         +GPT-4o)   (Curriculum)                          
      90
                 ↓
      91
          TTSStreamer → LiveKit → Student Speakers        
      92   ```

● Update(CLAUDE.md)
  ⎿  Added 13 lines, removed 1 line
      93
      94   ### Key Backend Modules
      95
      96 + #### Phase 1 (Audio Pipeline)                  
      97   | Module | Path | Purpose |
      98   |--------|------|---------|
      99   | `LiveKitBot` |
          `backend/realtime/livekit_bot.py` |
          Central orchestrator connecting all      
          components |
     ...
      102   | `STTStreamer` |
           `backend/speech/stt_streamer.py` |      
           Streaming speech-to-text |
      103   | `TTSStreamer` |
           `backend/speech/tts_streamer.py` |
           Streaming text-to-speech |
      104   | `InterruptionController` | `backend/        
           realtime/interruption_controller.py` |
           Handles student interruptions (<100ms
           target) |
      105 - | `ResponseGenerator` |                       
          -`backend/brain/response_generator.py` |        
          - Pattern-based responses (Phase 1), LLM        
          - in Phase 2 |                                  
      105
      106 + #### Phase 2 (Teacher Brain)                  
      107 + | Module | Path | Purpose |                   
      108 + |--------|------|---------|                   
      109 + | `TeacherBrain` |                            
          +`backend/brain/teacher_brain.py` | Main        
          + orchestrator - replaces                       
          +ResponseGenerator |                            
      110 + | `LLMController` |                           
          +`backend/brain/llm_controller.py` |            
          +OpenRouter GPT-4o-mini integration |           
      111 + | `ComprehensionAnalyzer` | `backend/p        
          +edagogy/comprehension_analyzer.py` |           
          +Analyzes student understanding |               
      112 + | `DecisionEngine` |                          
          +`backend/pedagogy/decision_engine.py` |        
          + Decides next teaching action |                
      113 + | `TeachingStrategy` |                        
          +`backend/pedagogy/teaching_strategy.py`        
          + | Selects teaching style/tone |               
      114 + | `RAGEngine` |                               
          +`backend/curriculum/rag_engine.py` |           
          +Retrieves curriculum content |                 
      115 + | `LessonTracker` |                           
          +`backend/curriculum/lesson_tracker.py`         
          +| Tracks lesson progress |                     
      116 + | `SessionMemory` |                           
          +`backend/memory/session_memory.py` |           
          +Manages session state |                        
      117 +                                               
      118   ### State Machine
      119
      120   Valid transitions defined in
           `backend/models/enums.py`:

● Update(CLAUDE.md)
  ⎿  Added 2 lines
      165   - **LiveKit**: WebRTC platform for
           real-time audio/video
      166   - **Deepgram/Whisper**: Speech-to-text        
      167   - **ElevenLabs/Azure**: Text-to-speech        
      168 + - **OpenRouter**: LLM API gateway             
          +(GPT-4o-mini for teacher brain)                
      169 + - **RAG Service**: Curriculum                 
          +retrieval at `https://documentsearch-pr        
          +oduction-c973.up.railway.app`
      170   - **D-ID**: Avatar generation (Phase   
           4)

● Read(backend\requirements.txt)
  ⎿  Read 71 lines

● Phase 2 implementation is complete. Here's a summary of what was created:

  Files Created/Modified

  New Files (Phase 2)

  backend/
  ├── models/teaching.py              # Pydantic models for teaching
  ├── config/teacher_config.py        # Teacher Brain settings
  ├── brain/
  │   ├── teacher_brain.py            # Main orchestrator 
  │   ├── llm_controller.py           # OpenRouter GPT-4o-mini client
  │   └── system_prompts.py           # LLM prompts       
  ├── pedagogy/
  │   ├── __init__.py
  │   ├── comprehension_analyzer.py   # Analyzes student understanding
  │   ├── decision_engine.py          # Decides teaching actions
  │   └── teaching_strategy.py        # Selects style/tone
  ├── curriculum/
  │   ├── __init__.py
  │   ├── rag_engine.py               # Your hosted RAG service client
  │   └── lesson_tracker.py           # Lesson progress tracking
  └── memory/
      ├── __init__.py
      └── session_memory.py           # Session state management

  Modified Files

  - backend/realtime/livekit_bot.py - Import + 1 line change to use TeacherBrain
  - backend/.env - Added Phase 2 config
  - .env.example - Added Phase 2 config template
  - CLAUDE.md - Updated to Phase 2

  Before You Run

  Add your OpenRouter API key to backend/.env:
  LLM_OPENROUTER_API_KEY=your-actual-openrouter-api-key   

  Get one at https://openrouter.ai/keys

  How It Works

  1. Student speaks → STT transcribes
  2. ComprehensionAnalyzer evaluates understanding        
  3. DecisionEngine picks action (explain/simplify/ask_check/advance...)
  4. TeachingStrategy selects tone (patient/encouraging/enthusiastic)
  5. RAGEngine retrieves curriculum content from your hosted service
  6. LLMController generates response via GPT-4o-mini     
  7. TTS speaks the response

  All Phase 1 audio pipeline (VAD, interruption <100ms, streaming) remains untouched.

✻ Worked for 12m 9s

❯ what you make senario and how i can test step by        
  step to see result                                      

● Let me explain the scenarios and give you a step-by-step testing guide.

  Supported Scenarios
  #: 1
  Scenario: Student confused
  What Triggers It: Says "I don't understand", "what?"    
  Teacher Response: Simplifies, uses analogy
  ────────────────────────────────────────
  #: 2
  Scenario: Student partially understands
  What Triggers It: Gives incomplete answer
  Teacher Response: Fills gaps, asks follow-up
  ────────────────────────────────────────
  #: 3
  Scenario: Student has misconception
  What Triggers It: Wrong answer detected
  Teacher Response: Corrects gently, explains why
  ────────────────────────────────────────
  #: 4
  Scenario: Student masters concept
  What Triggers It: Correct, confident answer
  Teacher Response: Advances to next topic
  ────────────────────────────────────────
  #: 5
  Scenario: Student asks question
  What Triggers It: "What is...?", "How does...?"
  Teacher Response: Answers using RAG content
  ────────────────────────────────────────
  #: 6
  Scenario: Student goes off-topic
  What Triggers It: Talks about unrelated things
  Teacher Response: Acknowledges, redirects
  ────────────────────────────────────────
  #: 7
  Scenario: Student is silent
  What Triggers It: No response for 8+ seconds
  Teacher Response: Prompts gently
  ────────────────────────────────────────
  #: 8
  Scenario: Student frustrated
  What Triggers It: "This is hard", "I give up"
  Teacher Response: Motivates, slows down
  ────────────────────────────────────────
  #: 9
  Scenario: Student bored
  What Triggers It: Short answers, disengaged
  Teacher Response: Speeds up or gives exercise
  ────────────────────────────────────────
  #: 10
  Scenario: Student interrupts
  What Triggers It: Speaks while teacher talking
  Teacher Response: Stops immediately (<100ms)
  ---
  Step-by-Step Testing

  Step 1: Add Your OpenRouter API Key

● Read(backend\.env)
  ⎿  Read 50 lines
  ⎿  You've hit your limit · resets 7pm (Etc/GMT-1)       
     Opening your options…
