; ---- 1001A540 ----
?_3073:
    push ebp
    mov ebp, esp
    push edi
    mov edi, dword [ebp+8H]
    xor eax, eax
    or ecx, 0FFFFFFFFH
    repne scasb
    inc ecx
    neg ecx
    dec edi
    mov al, byte [ebp+0CH]
    std
    repne scasb
    inc edi
    cmp byte [edi], al
    jz ?_3074
    xor eax, eax
    jmp ?_3075
?_3074: mov eax, edi
?_3075: cld
    pop edi
    leave
    ret
