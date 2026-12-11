; ---- 100203A2 ----
?_4220:
    mov eax, dword [esp+4H]
    push ebx
    mov ecx, eax
    and eax, 1FH
    sar ecx, 5
    push esi
    push edi
    mov esi, dword [?_5809+ecx*4]
    lea ebx, [?_5809+ecx*4]
    lea edi, [eax+eax*8]
    shl edi, 2
    add esi, edi
    cmp dword [esi+8H], 0
    jnz ?_4222
    push 17
    call ?_3610
    cmp dword [esi+8H], 0
    pop ecx
    jnz ?_4221
    lea eax, [esi+0CH]
    push eax
    call near [imp_InitializeCriticalSection]
    inc dword [esi+8H]
?_4221: push 17
    call ?_3615
    pop ecx
?_4222: mov eax, dword [ebx]
    lea eax, [eax+edi+0CH]
    push eax
    call near [imp_EnterCriticalSection]
    pop edi
    pop esi
    pop ebx
    ret
