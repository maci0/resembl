; ---- 10014F30 ----
?_2314:
    push ebx
    push ebp
    mov ebp, dword [esp+0CH]
    push esi
    mov esi, dword [esp+18H]
    push edi
    mov edi, dword [esp+18H]
    xor ecx, ecx
    lea eax, [ebp+9H]
    or dl, 0FFFFFFFFH
?_2315: xor ebx, ebx
    mov bl, byte [eax-1H]
    cmp ebx, edi
    jnz ?_2316
    xor ebx, ebx
    mov bl, byte [eax]
    cmp ebx, esi
    jnz ?_2316
    cmp byte [eax+4H], dl
    jnz ?_2317
?_2316: inc ecx
    add eax, 24
    cmp ecx, 64
    jl ?_2315
    pop edi
    pop esi
    pop ebp
    xor eax, eax
    pop ebx
    ret
