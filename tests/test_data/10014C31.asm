; ---- 10014C31 ----
?_2286:
    mov edx, dword [esp+14H]
    xor ecx, ecx
    mov eax, ?_5762
    mov esi, dword [edx+14H]
    lea edi, [edx+14H]
?_2287: cmp dword [eax], esi
    jz ?_2289
    add eax, 2507364
    inc ecx
    cmp eax, ?_5771
    jl ?_2287
    mov byte [edx], 2
?_2288: push edx
    push ebx
    call ?_1110
    add esp, 8
    inc eax
    neg eax
    sbb eax, eax
    pop edi
    neg eax
    pop esi
    dec eax
    pop ebx
    ret
