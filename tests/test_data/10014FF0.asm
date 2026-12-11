; ---- 10014FF0 ----
?_2322:
    push ecx
    mov eax, dword [esp+8H]
    push ebx
    push ebp
    push esi
    xor esi, esi
    xor ecx, ecx
    add eax, 8
    push edi
    or dl, 0FFFFFFFFH
?_2323: cmp byte [eax+5H], dl
    jnz ?_2324
    mov esi, 1
    jmp ?_2325
?_2324: mov edi, dword [esp+1CH]
    xor ebx, ebx
    mov bl, byte [eax]
    cmp ebx, edi
    jnz ?_2325
    mov edi, dword [esp+20H]
    xor ebx, ebx
    mov bl, byte [eax+1H]
    cmp ebx, edi
    jz ?_2326
?_2325: inc ecx
    add eax, 24
    cmp ecx, 64
    jl ?_2323
    test esi, esi
    jnz ?_2327
?_2326: pop edi
    pop esi
    pop ebp
    xor eax, eax
    pop ebx
    pop ecx
    ret
