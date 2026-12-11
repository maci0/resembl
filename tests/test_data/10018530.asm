; ---- 10018530 ----
?_2824:
    mov eax, dword [esp+4H]
    sub esp, 1100
    push ebx
    push ebp
    push esi
    push edi
    push eax
    call ?_2817
    mov ebp, eax
    add esp, 4
    test ebp, ebp
    jnz ?_2825
    pop edi
    pop esi
    pop ebp
    or eax, 0FFFFFFFFH
    pop ebx
    add esp, 1100
    ret
