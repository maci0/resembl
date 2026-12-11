; ---- 1001A18A ----
?_3029:
    push esi
    mov esi, dword [esp+8H]
    push edi
    or edi, 0FFFFFFFFH
    test byte [esi+0CH], 40H
    jz ?_3030
    and dword [esi+0CH], 00H
    jmp ?_3031
?_3030: push esi
    call ?_3366
    push esi
    call ?_3032
    push esi
    mov edi, eax
    call ?_3370
    add esp, 12
?_3031: mov eax, edi
    pop edi
    pop esi
    ret
