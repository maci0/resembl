; ---- 10020142 ----
?_4192:
    push ecx
    push ecx
    push ebx
    push ebp
    push esi
    push edi
    push 18
    or edi, 0FFFFFFFFH
    call ?_3610
    xor ebx, ebx
    pop ecx
    mov dword [esp+10H], ebx
    mov dword [esp+14H], ebx
    mov ebp, ?_5809
?_4193: mov esi, dword [ebp]
    test esi, esi
    je ?_4200
    lea eax, [esi+480H]
?_4194: cmp esi, eax
    jnc ?_4199
    test byte [esi+4H], 01H
    jnz ?_4197
    cmp dword [esi+8H], 0
    jnz ?_4196
    push 17
    call ?_3610
    cmp dword [esi+8H], 0
    pop ecx
    jnz ?_4195
    lea eax, [esi+0CH]
    push eax
    call near [imp_InitializeCriticalSection]
    inc dword [esi+8H]
?_4195: push 17
    call ?_3615
    pop ecx
?_4196: lea ebx, [esi+0CH]
    push ebx
    call near [imp_EnterCriticalSection]
    test byte [esi+4H], 01H
    jz ?_4198
    push ebx
    call near [imp_LeaveCriticalSection]
    mov ebx, dword [esp+10H]
?_4197: mov eax, dword [ebp]
    add esi, 36
    add eax, 1152
    jmp ?_4194
?_4198: or dword [esi], 0FFFFFFFFH
    mov eax, esi
    sub eax, dword [ebp]
    push 36
    pop ecx
    cdq
    idiv ecx
    mov edi, eax
    add edi, dword [esp+14H]
    cmp edi, -1
    jnz ?_4203
    mov ebx, dword [esp+10H]
?_4199: add dword [esp+14H], 32
    add ebp, 4
    inc ebx
    cmp ebp, ?_5811
    mov dword [esp+10H], ebx
    jl ?_4193
    jmp ?_4203
?_4200: mov esi, 1152
    push esi
    call ?_3109
    test eax, eax
    pop ecx
    jz ?_4203
    add dword [?_5811], 32
    lea ecx, [?_5809+ebx*4]
    lea edx, [eax+480H]
    mov dword [ecx], eax
?_4201: cmp eax, edx
    jnc ?_4202
    and byte [eax+4H], 00H
    or dword [eax], 0FFFFFFFFH
    and dword [eax+8H], 00H
    mov byte [eax+5H], 10
    mov edx, dword [ecx]
    add eax, 36
    add edx, esi
    jmp ?_4201
?_4202: shl ebx, 5
    mov edi, ebx
    push edi
    call ?_4220
    pop ecx
?_4203: push 18
    call ?_3615
    pop ecx
    mov eax, edi
    pop edi
    pop esi
    pop ebp
    pop ebx
    pop ecx
    pop ecx
    ret
