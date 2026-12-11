; ---- 10022EF2 ----
?_4771:
    call ?_3107
    mov dword [eax], 22
    or eax, 0FFFFFFFFH
    pop esi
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
    mov eax, dword [esp+8H]
    mov ecx, dword [esp+10H]
    or ecx, eax
    mov ecx, dword [esp+0CH]
    jnz ?_4772
    mov eax, dword [esp+4H]
    mul ecx
    ret 16
