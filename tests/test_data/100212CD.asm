; ---- 100212CD ----
?_4399:
    mov eax, dword [esp+8H]
    and eax, 0FFF7FFFFH
    push eax
    push dword [esp+8H]
    call ?_4398
    pop ecx
    pop ecx
    ret
