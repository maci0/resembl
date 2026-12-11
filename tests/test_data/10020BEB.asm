; ---- 10020BEB ----
?_4311:
    push ebx
    push esi
    push edi
    xor edi, edi
    cmp dword [?_5482], edi
    jnz ?_4313
?_4312: xor eax, eax
    jmp ?_4322
?_4313: mov esi, dword [esp+10H]
    push 1
    pop ebx
    mov eax, dword [esi+14H]
    cmp eax, dword [?_5488]
    jnz ?_4314
    cmp eax, dword [?_5491]
    je ?_4320
?_4314: cmp dword [?_5595], edi
    je ?_4319
    movzx ecx, word [?_5615]
    push ecx
    cmp word [?_5608], di
    movzx ecx, word [?_5614]
    push ecx
    movzx ecx, word [?_5613]
    push ecx
    movzx ecx, word [?_5612]
    push ecx
    jnz ?_4315
    movzx ecx, word [?_5610]
    push edi
    push ecx
    movzx ecx, word [?_5611]
    push ecx
    movzx ecx, word [?_5609]
    push ecx
    push eax
    push ebx
    jmp ?_4316
?_4315: movzx ecx, word [?_5611]
    push ecx
    push edi
    movzx ecx, word [?_5609]
    push edi
    push ecx
    push eax
    push edi
?_4316: push ebx
    call ?_4327
    movzx eax, word [?_5605]
    add esp, 44
    cmp word [?_5598], di
    push eax
    movzx eax, word [?_5604]
    push eax
    movzx eax, word [?_5603]
    push eax
    movzx eax, word [?_5602]
    push eax
    jnz ?_4318
    movzx eax, word [?_5600]
    push edi
    push eax
    movzx eax, word [?_5601]
    push eax
    movzx eax, word [?_5599]
    push eax
    push dword [esi+14H]
    push ebx
?_4317: push edi
    call ?_4327
    add esp, 44
    jmp ?_4320
?_4318: movzx eax, word [?_5601]
    push eax
    push edi
    movzx eax, word [?_5599]
    push edi
    push eax
    push dword [esi+14H]
    push edi
    jmp ?_4317
?_4319: push edi
    push edi
    push edi
    push 2
    push edi
    push edi
    push ebx
    push 4
    push eax
    push ebx
    push ebx
    call ?_4327
    push edi
    push edi
    push edi
    push 2
    push edi
    push edi
    push 5
    push 10
    push dword [esi+14H]
    push ebx
    push edi
    call ?_4327
    add esp, 88
?_4320: mov edx, dword [?_5489]
    mov eax, dword [?_5492]
    mov ecx, dword [esi+1CH]
    cmp edx, eax
    jge ?_4323
    cmp ecx, edx
    jl ?_4312
    cmp ecx, eax
    jg ?_4312
    cmp ecx, edx
    jle ?_4324
    cmp ecx, eax
    jge ?_4324
?_4321: mov eax, ebx
?_4322: pop edi
    pop esi
    pop ebx
    ret
?_4323: cmp ecx, eax
    jl ?_4321
    cmp ecx, edx
    jg ?_4321
    cmp ecx, eax
    jle ?_4324
    cmp ecx, edx
    jl ?_4312
?_4324: mov eax, dword [esi+8H]
    imul eax, eax, 60
    add eax, dword [esi+4H]
    imul eax, eax, 60
    add eax, dword [esi]
    imul eax, eax, 1000
    cmp ecx, edx
    jnz ?_4326
    xor ecx, ecx
    cmp eax, dword [?_5490]
    setge cl
?_4325: mov eax, ecx
    jmp ?_4322
