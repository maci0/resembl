; ---- 10021200 ----
?_4389:
    push ebp
    mov ebp, esp
    push edi
    push esi
    push ebx
    mov ecx, dword [ebp+10H]
    jecxz ?_4391
    mov ebx, ecx
    mov edi, dword [ebp+8H]
    mov esi, edi
    xor eax, eax
    repne scasb
    neg ecx
    add ecx, ebx
    mov edi, esi
    mov esi, dword [ebp+0CH]
    repe cmpsb
    mov al, byte [esi-1H]
    xor ecx, ecx
    cmp al, byte [edi-1H]
    ja ?_4390
    jz ?_4391
    dec ecx
    dec ecx
?_4390: not ecx
?_4391: mov eax, ecx
    pop ebx
    pop esi
    pop edi
    leave
    ret
    int 3
    int 3
    int 3
    int 3
    int 3
    int 3
    int 3
    int 3
