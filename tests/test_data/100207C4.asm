; ---- 100207C4 ----
?_4271:
    cmp dword [?_5589], 0
    jnz ?_4272
    mov cx, word [ebp+0CH]
    cmp cx, 255
    ja ?_4273
    push 1
    mov byte [eax], cl
    pop eax
    pop ebp
    ret
?_4272: lea ecx, [ebp+8H]
    and dword [ebp+8H], 00H
    push ecx
    push 0
    push dword [?_5477]
    push eax
    lea eax, [ebp+0CH]
    push 1
    push eax
    push 544
    push dword [?_5590]
    call near [imp_WideCharToMultiByte]
    test eax, eax
    jz ?_4273
    cmp dword [ebp+8H], 0
    jz ?_4274
?_4273: call ?_3107
    mov dword [eax], 42
    or eax, 0FFFFFFFFH
?_4274: pop ebp
    ret
    int 3
    int 3
    int 3
    int 3
    int 3
    int 3
    int 3
    int 3
    int 3
    int 3
    int 3
    int 3
    int 3
    int 3
    int 3
