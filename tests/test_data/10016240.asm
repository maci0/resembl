; ---- 10016240 ----
?_2458:
    mov edx, dword [esp+4H]
    xor ecx, ecx
    mov eax, edx
    push esi
    shl eax, 4
    add eax, edx
    mov esi, dword [esp+0CH]
    push edi
    lea eax, [eax+eax*4]
    lea edx, [edx+eax*8]
    shl edx, 4
    lea eax, [?_5667+edx]
?_2459: xor edi, edi
    mov di, word [eax]
    cmp edi, esi
    jz ?_2460
    inc ecx
    add eax, 128
    cmp ecx, 85
    jl ?_2459
    pop edi
    xor eax, eax
    pop esi
    ret
