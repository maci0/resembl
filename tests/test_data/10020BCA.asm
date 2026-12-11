; ---- 10020BCA ----
?_4310:
    push esi
    push 11
    call ?_3610
    push dword [esp+0CH]
    call ?_4311
    push 11
    mov esi, eax
    call ?_3615
    add esp, 12
    mov eax, esi
    pop esi
    ret
